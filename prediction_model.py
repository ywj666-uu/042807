#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
预测模型模块
============
使用Prophet进行时间序列预测，实现从"展示历史"到"预知未来"的跨越

主要功能：
1. Prophet时间序列预测模型
2. 拥挤度、客流预测
3. 模型训练、保存、加载
4. 预测结果评估
5. 备用预测方法（当Prophet不可用时）
"""

import pandas as pd
import numpy as np
from datetime import datetime, timedelta
from typing import Dict, List, Optional, Tuple
from dataclasses import dataclass
import os
import json
import warnings
warnings.filterwarnings('ignore')

try:
    from prophet import Prophet
    PROPHET_AVAILABLE = True
    print("[预测模型] Prophet已加载，将使用Prophet进行预测")
except ImportError:
    PROPHET_AVAILABLE = False
    print("[预测模型] 警告: Prophet未安装，将使用备用统计预测方法")
    print("[预测模型] 安装命令: pip install prophet")


@dataclass
class PredictionResult:
    station_name: str
    prediction_time: datetime
    target_time: datetime
    predicted_value: float
    lower_bound: float
    upper_bound: float
    confidence: float
    prediction_type: str
    
    def to_dict(self) -> Dict:
        return {
            "station_name": self.station_name,
            "prediction_time": self.prediction_time.strftime("%Y-%m-%d %H:%M:%S"),
            "target_time": self.target_time.strftime("%Y-%m-%d %H:%M:%S"),
            "predicted_value": round(self.predicted_value, 1),
            "lower_bound": round(self.lower_bound, 1),
            "upper_bound": round(self.upper_bound, 1),
            "confidence": round(self.confidence, 2),
            "prediction_type": self.prediction_type
        }


class BackupPredictor:
    def __init__(self):
        self.historical_patterns = {}
        self.is_trained = False
    
    def train(self, df: pd.DataFrame, value_col: str = "congestion_index"):
        if df.empty or value_col not in df.columns:
            return False
        
        if "ds" in df.columns:
            df = df.copy()
            df["hour"] = pd.to_datetime(df["ds"]).dt.hour
            df["day_of_week"] = pd.to_datetime(df["ds"]).dt.dayofweek
        elif "timestamp" in df.columns:
            df = df.copy()
            df["hour"] = pd.to_datetime(df["timestamp"]).dt.hour
            df["day_of_week"] = pd.to_datetime(df["timestamp"]).dt.dayofweek
        else:
            df = df.copy()
            df["hour"] = df.get("hour", 12)
            df["day_of_week"] = df.get("day_of_week", 0)
        
        for (hour, day), group in df.groupby(["hour", "day_of_week"]):
            key = f"hour_{hour}_dow_{day}"
            values = group[value_col].dropna()
            if len(values) > 0:
                self.historical_patterns[key] = {
                    "mean": values.mean(),
                    "std": values.std(),
                    "min": values.min(),
                    "max": values.max(),
                    "count": len(values)
                }
        
        overall_values = df[value_col].dropna()
        if len(overall_values) > 0:
            self.historical_patterns["overall"] = {
                "mean": overall_values.mean(),
                "std": overall_values.std(),
                "min": overall_values.min(),
                "max": overall_values.max(),
                "count": len(overall_values)
            }
        
        self.is_trained = len(self.historical_patterns) > 0
        return self.is_trained
    
    def predict(self, target_time: datetime, confidence: float = 0.95) -> Tuple[float, float, float]:
        if not self.is_trained or not self.historical_patterns:
            default_mean = 50.0
            default_std = 15.0
            return default_mean, default_mean - 2*default_std, default_mean + 2*default_std
        
        hour = target_time.hour
        day_of_week = target_time.weekday()
        
        key = f"hour_{hour}_dow_{day_of_week}"
        pattern = self.historical_patterns.get(key)
        
        if pattern is None:
            pattern = self.historical_patterns.get("overall", {"mean": 50.0, "std": 15.0})
        
        mean = pattern["mean"]
        std = pattern.get("std", 10.0)
        
        z_score = 1.96 if confidence >= 0.95 else 1.64
        
        variation = np.random.normal(0, std * 0.3)
        predicted = mean + variation
        predicted = max(0, min(100, predicted))
        
        lower = max(0, predicted - z_score * std)
        upper = min(100, predicted + z_score * std)
        
        return predicted, lower, upper


class StationPredictor:
    def __init__(self, station_name: str):
        self.station_name = station_name
        self.model = None
        self.backup_predictor = BackupPredictor()
        self.training_data: Optional[pd.DataFrame] = None
        self.last_training_time: Optional[datetime] = None
        self.use_prophet = PROPHET_AVAILABLE
    
    def prepare_training_data(self, df: pd.DataFrame, 
                               time_col: str = "timestamp",
                               value_col: str = "congestion_index") -> pd.DataFrame:
        if df.empty:
            return pd.DataFrame()
        
        prophet_df = pd.DataFrame()
        
        if time_col in df.columns:
            prophet_df["ds"] = pd.to_datetime(df[time_col])
        elif "ds" in df.columns:
            prophet_df["ds"] = pd.to_datetime(df["ds"])
        else:
            base_date = datetime(2024, 1, 1)
            prophet_df["ds"] = [base_date + timedelta(hours=i) for i in range(len(df))]
        
        if value_col in df.columns:
            prophet_df["y"] = df[value_col]
        elif "y" in df.columns:
            prophet_df["y"] = df["y"]
        else:
            prophet_df["y"] = 50.0
        
        prophet_df = prophet_df.dropna()
        return prophet_df
    
    def train(self, df: pd.DataFrame, 
              time_col: str = "timestamp",
              value_col: str = "congestion_index") -> bool:
        if df.empty:
            print(f"[预测模型] {self.station_name}: 训练数据为空")
            return False
        
        training_df = self.prepare_training_data(df, time_col, value_col)
        
        if len(training_df) < 10:
            print(f"[预测模型] {self.station_name}: 数据点不足({len(training_df)}), 使用备用预测器")
            self.backup_predictor.train(df, value_col)
            self.training_data = training_df
            self.last_training_time = datetime.now()
            return True
        
        self.training_data = training_df
        self.last_training_time = datetime.now()
        
        if self.use_prophet and PROPHET_AVAILABLE:
            try:
                self.model = Prophet(
                    yearly_seasonality=False,
                    weekly_seasonality=True,
                    daily_seasonality=True,
                    changepoint_prior_scale=0.01,
                    seasonality_prior_scale=10.0
                )
                
                self.model.add_seasonality(name='hourly', period=24, fourier_order=5)
                self.model.add_seasonality(name='morning_peak', period=24, fourier_order=3)
                self.model.add_seasonality(name='evening_peak', period=24, fourier_order=3)
                
                self.model.fit(training_df)
                
                print(f"[预测模型] {self.station_name}: Prophet模型训练完成 ({len(training_df)} 数据点)")
                return True
                
            except Exception as e:
                print(f"[预测模型] {self.station_name}: Prophet训练失败，使用备用方法: {e}")
                self.use_prophet = False
        
        self.backup_predictor.train(df, value_col)
        print(f"[预测模型] {self.station_name}: 备用预测器训练完成")
        return True
    
    def predict(self, periods: int = 12, freq: str = "H", 
                confidence: float = 0.95) -> List[PredictionResult]:
        results = []
        now = datetime.now()
        
        if self.use_prophet and self.model is not None:
            try:
                future = self.model.make_future_dataframe(periods=periods, freq=freq)
                forecast = self.model.predict(future)
                
                future_predictions = forecast.tail(periods)
                
                for _, row in future_predictions.iterrows():
                    target_time = row["ds"].to_pydatetime()
                    
                    predicted = max(0, min(100, row["yhat"]))
                    lower = max(0, min(100, row["yhat_lower"]))
                    upper = max(0, min(100, row["yhat_upper"]))
                    
                    conf = min(1.0, 1.0 - (upper - lower) / 100.0)
                    
                    results.append(PredictionResult(
                        station_name=self.station_name,
                        prediction_time=now,
                        target_time=target_time,
                        predicted_value=predicted,
                        lower_bound=lower,
                        upper_bound=upper,
                        confidence=conf,
                        prediction_type="prophet"
                    ))
                
                return results
                
            except Exception as e:
                print(f"[预测模型] {self.station_name}: Prophet预测失败，使用备用方法: {e}")
        
        for i in range(periods):
            target_time = now + timedelta(hours=i+1)
            
            predicted, lower, upper = self.backup_predictor.predict(target_time, confidence)
            
            conf = min(1.0, 1.0 - (upper - lower) / 100.0)
            
            results.append(PredictionResult(
                station_name=self.station_name,
                prediction_time=now,
                target_time=target_time,
                predicted_value=predicted,
                lower_bound=lower,
                upper_bound=upper,
                confidence=conf,
                prediction_type="statistical"
            ))
        
        return results
    
    def predict_single(self, target_time: datetime, 
                       confidence: float = 0.95) -> PredictionResult:
        now = datetime.now()
        
        if self.use_prophet and self.model is not None:
            try:
                future = pd.DataFrame({"ds": [target_time]})
                forecast = self.model.predict(future)
                
                predicted = max(0, min(100, forecast["yhat"].iloc[0]))
                lower = max(0, min(100, forecast["yhat_lower"].iloc[0]))
                upper = max(0, min(100, forecast["yhat_upper"].iloc[0]))
                
                conf = min(1.0, 1.0 - (upper - lower) / 100.0)
                
                return PredictionResult(
                    station_name=self.station_name,
                    prediction_time=now,
                    target_time=target_time,
                    predicted_value=predicted,
                    lower_bound=lower,
                    upper_bound=upper,
                    confidence=conf,
                    prediction_type="prophet"
                )
            except:
                pass
        
        predicted, lower, upper = self.backup_predictor.predict(target_time, confidence)
        conf = min(1.0, 1.0 - (upper - lower) / 100.0)
        
        return PredictionResult(
            station_name=self.station_name,
            prediction_time=now,
            target_time=target_time,
            predicted_value=predicted,
            lower_bound=lower,
            upper_bound=upper,
            confidence=conf,
            prediction_type="statistical"
        )
    
    def get_model_info(self) -> Dict:
        return {
            "station_name": self.station_name,
            "use_prophet": self.use_prophet and self.model is not None,
            "is_trained": self.training_data is not None and len(self.training_data) > 0,
            "training_points": len(self.training_data) if self.training_data is not None else 0,
            "last_training": self.last_training_time.isoformat() if self.last_training_time else None
        }


class PredictionManager:
    def __init__(self, data_dir: str = "./data"):
        self.data_dir = data_dir
        self.predictors: Dict[str, StationPredictor] = {}
        self.global_training_data: Optional[pd.DataFrame] = None
        
        print(f"[预测管理器] 初始化完成")
        if not PROPHET_AVAILABLE:
            print("[预测管理器] 提示: 安装Prophet可获得更准确的预测")
            print("[预测管理器]   pip install prophet")
    
    def load_historical_data(self) -> pd.DataFrame:
        flow_file = os.path.join(self.data_dir, "passenger_flow.csv")
        congestion_file = os.path.join(self.data_dir, "congestion.csv")
        
        dfs = []
        
        if os.path.exists(flow_file):
            df_flow = pd.read_csv(flow_file, encoding="utf-8-sig")
            if "date" in df_flow.columns:
                df_flow["timestamp"] = pd.to_datetime(df_flow["date"])
            dfs.append(df_flow)
        
        if os.path.exists(congestion_file):
            df_congestion = pd.read_csv(congestion_file, encoding="utf-8-sig")
            dfs.append(df_congestion)
        
        if dfs:
            self.global_training_data = pd.concat(dfs, ignore_index=True)
            print(f"[预测管理器] 加载历史数据: {len(self.global_training_data)} 条记录")
            return self.global_training_data
        
        return pd.DataFrame()
    
    def generate_synthetic_history(self, station_name: str, 
                                    days: int = 14) -> pd.DataFrame:
        from config import STATION_IMPORTANCE, TIME_PERIODS
        
        records = []
        importance = STATION_IMPORTANCE.get(station_name, 5)
        base_date = datetime.now() - timedelta(days=days)
        
        for day in range(days):
            for hour in range(6, 24):
                timestamp = base_date + timedelta(days=day, hours=hour)
                
                if 7 <= hour < 9:
                    period = "早高峰"
                elif 9 <= hour < 17:
                    period = "平峰"
                elif 17 <= hour < 19:
                    period = "晚高峰"
                else:
                    period = "夜间"
                
                congestion_factor = TIME_PERIODS.get(period, {}).get("congestion_factor", 1.0)
                
                base_congestion = importance * 8
                congestion = base_congestion * congestion_factor
                congestion += np.random.normal(0, 10)
                congestion = max(0, min(100, congestion))
                
                records.append({
                    "station_name": station_name,
                    "timestamp": timestamp,
                    "congestion_index": congestion,
                    "hour": hour,
                    "day_of_week": timestamp.weekday()
                })
        
        return pd.DataFrame(records)
    
    def train_station(self, station_name: str, 
                      historical_df: pd.DataFrame = None) -> bool:
        if station_name in self.predictors:
            return True
        
        predictor = StationPredictor(station_name)
        
        if historical_df is None or historical_df.empty:
            station_data = self.generate_synthetic_history(station_name)
        else:
            if "station_name" in historical_df.columns:
                station_data = historical_df[historical_df["station_name"] == station_name]
            else:
                station_data = historical_df
        
        success = predictor.train(station_data)
        
        if success:
            self.predictors[station_name] = predictor
        
        return success
    
    def train_all_stations(self, station_names: List[str] = None) -> int:
        if station_names is None:
            from config import LINES_CONFIG
            station_names = []
            for line_info in LINES_CONFIG.values():
                station_names.extend(line_info["stations"])
            station_names = list(set(station_names))
        
        self.load_historical_data()
        
        trained_count = 0
        print(f"[预测管理器] 开始训练 {len(station_names)} 个站点的预测模型...")
        
        for i, station in enumerate(station_names):
            if self.train_station(station, self.global_training_data):
                trained_count += 1
            
            if (i + 1) % 20 == 0:
                print(f"[预测管理器] 进度: {i+1}/{len(station_names)}")
        
        print(f"[预测管理器] 训练完成: {trained_count}/{len(station_names)} 个站点")
        return trained_count
    
    def predict_station(self, station_name: str, 
                        periods: int = 12,
                        confidence: float = 0.95) -> List[PredictionResult]:
        if station_name not in self.predictors:
            self.train_station(station_name)
        
        if station_name in self.predictors:
            return self.predictors[station_name].predict(periods, confidence=confidence)
        
        return []
    
    def predict_all_stations(self, horizon_hours: int = 3,
                              confidence: float = 0.95) -> Dict[str, List[PredictionResult]]:
        results = {}
        
        for station_name, predictor in self.predictors.items():
            predictions = predictor.predict(horizon_hours, confidence=confidence)
            if predictions:
                results[station_name] = predictions
        
        return results
    
    def get_congestion_forecast(self, station_name: str,
                                 target_time: datetime = None) -> Optional[PredictionResult]:
        if target_time is None:
            target_time = datetime.now() + timedelta(hours=1)
        
        if station_name not in self.predictors:
            self.train_station(station_name)
        
        if station_name in self.predictors:
            return self.predictors[station_name].predict_single(target_time)
        
        return None
    
    def find_high_risk_stations(self, threshold: float = 80.0,
                                 horizon_hours: int = 3) -> List[Dict]:
        high_risk = []
        
        for station_name, predictor in self.predictors.items():
            predictions = predictor.predict(horizon_hours)
            
            for pred in predictions:
                if pred.predicted_value >= threshold:
                    high_risk.append({
                        "station_name": station_name,
                        "predicted_congestion": round(pred.predicted_value, 1),
                        "lower_bound": round(pred.lower_bound, 1),
                        "upper_bound": round(pred.upper_bound, 1),
                        "target_time": pred.target_time,
                        "confidence": round(pred.confidence, 2),
                        "risk_level": "high" if pred.predicted_value >= 90 else "medium"
                    })
                    break
        
        high_risk.sort(key=lambda x: x["predicted_congestion"], reverse=True)
        return high_risk
    
    def get_stats(self) -> Dict:
        return {
            "total_predictors": len(self.predictors),
            "prophet_available": PROPHET_AVAILABLE,
            "stations_trained": [s for s, p in self.predictors.items() if p.get_model_info()["is_trained"]]
        }


def get_congestion_level(value: float) -> str:
    if value < 30:
        return "畅通"
    elif value < 60:
        return "舒适"
    elif value < 80:
        return "拥挤"
    else:
        return "非常拥挤"


if __name__ == "__main__":
    print("="*60)
    print("预测模型模块测试")
    print("="*60)
    
    manager = PredictionManager()
    
    test_stations = ["西直门", "国贸", "中关村", "朝阳门"]
    
    print(f"\n训练测试站点模型: {test_stations}")
    for station in test_stations:
        manager.train_station(station)
    
    print("\n" + "-"*60)
    print("测试预测功能")
    print("-"*60)
    
    for station in test_stations[:2]:
        print(f"\n【{station}】未来3小时预测:")
        predictions = manager.predict_station(station, periods=3)
        
        for pred in predictions:
            level = get_congestion_level(pred.predicted_value)
            print(f"  {pred.target_time.strftime('%H:%M')}: "
                  f"{pred.predicted_value:.1f} ({level}) "
                  f"[{pred.lower_bound:.0f}-{pred.upper_bound:.0f}] "
                  f"置信度: {pred.confidence:.0%}")
    
    print("\n" + "-"*60)
    print("高风险站点检测 (阈值: 80)")
    print("-"*60)
    
    high_risk = manager.find_high_risk_stations(threshold=80, horizon_hours=3)
    
    if high_risk:
        print(f"\n发现 {len(high_risk)} 个高风险站点:")
        for risk in high_risk[:5]:
            print(f"  ⚠️ {risk['station_name']}: "
                  f"预测拥挤度 {risk['predicted_congestion']} "
                  f"({risk['target_time'].strftime('%H:%M')})")
    else:
        print("\n当前没有检测到高风险站点")
    
    print("\n" + "="*60)
    print("测试完成")
    print("="*60)
