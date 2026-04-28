#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
动态预警系统模块
================
实现实时预警机制，当预测站点即将拥堵时自动触发预警，
并实时重算推荐路径

主要功能：
1. 阈值触发预警机制
2. 实时监控数据流
3. 预警订阅/推送
4. 路径自动重算
5. 预警历史记录
6. 预警等级分级
"""

import threading
import time
from datetime import datetime, timedelta
from typing import Dict, List, Callable, Optional, Set
from dataclasses import dataclass, field
from collections import deque
import enum
import json
import os

from realtime_data_stream import RealTimeDataStream, RealTimeData
from prediction_model import PredictionManager, PredictionResult


class AlertLevel(enum.Enum):
    INFO = "info"
    WARNING = "warning"
    DANGER = "danger"
    CRITICAL = "critical"
    
    @classmethod
    def from_congestion(cls, value: float) -> 'AlertLevel':
        if value < 60:
            return cls.INFO
        elif value < 80:
            return cls.WARNING
        elif value < 90:
            return cls.DANGER
        else:
            return cls.CRITICAL


@dataclass
class Alert:
    alert_id: str
    station_name: str
    alert_level: AlertLevel
    alert_type: str
    message: str
    congestion_value: float
    predicted: bool
    target_time: datetime
    created_time: datetime
    acknowledged: bool = False
    acknowledged_time: Optional[datetime] = None
    
    def to_dict(self) -> Dict:
        return {
            "alert_id": self.alert_id,
            "station_name": self.station_name,
            "alert_level": self.alert_level.value,
            "alert_type": self.alert_type,
            "message": self.message,
            "congestion_value": round(self.congestion_value, 1),
            "predicted": self.predicted,
            "target_time": self.target_time.strftime("%Y-%m-%d %H:%M:%S"),
            "created_time": self.created_time.strftime("%Y-%m-%d %H:%M:%S"),
            "acknowledged": self.acknowledged,
            "acknowledged_time": self.acknowledged_time.strftime("%Y-%m-%d %H:%M:%S") if self.acknowledged_time else None
        }


@dataclass 
class RouteUpdate:
    update_id: str
    original_path: List[str]
    new_path: List[str]
    reason: str
    affected_stations: List[str]
    created_time: datetime
    
    def to_dict(self) -> Dict:
        return {
            "update_id": self.update_id,
            "original_path": self.original_path,
            "new_path": self.new_path,
            "reason": self.reason,
            "affected_stations": self.affected_stations,
            "created_time": self.created_time.strftime("%Y-%m-%d %H:%M:%S")
        }


class AlertSystem:
    def __init__(self, 
                 data_stream: RealTimeDataStream = None,
                 prediction_manager: PredictionManager = None,
                 path_recommender = None):
        
        self.data_stream = data_stream
        self.prediction_manager = prediction_manager
        self.path_recommender = path_recommender
        
        self.alert_thresholds = {
            "warning": 70.0,
            "danger": 80.0,
            "critical": 90.0
        }
        
        self.cooldown_minutes = 5
        self.prediction_horizon = 3
        
        self.alert_history: deque = deque(maxlen=1000)
        self.active_alerts: Dict[str, Alert] = {}
        self.recent_alerts: Set[str] = set()
        
        self.alert_subscribers: List[Callable[[Alert], None]] = []
        self.route_subscribers: List[Callable[[RouteUpdate], None]] = []
        
        self.monitored_routes: Dict[str, Dict] = {}
        
        self.is_monitoring = False
        self.monitor_thread: Optional[threading.Thread] = None
        
        self.alert_counter = 0
        self.route_update_counter = 0
        
        print("[预警系统] 初始化完成")
    
    def set_thresholds(self, warning: float = 70.0, danger: float = 80.0, critical: float = 90.0):
        self.alert_thresholds = {
            "warning": warning,
            "danger": danger,
            "critical": critical
        }
        print(f"[预警系统] 阈值已更新: 警告={warning}, 危险={danger}, 严重={critical}")
    
    def set_cooldown(self, minutes: int):
        self.cooldown_minutes = minutes
        print(f"[预警系统] 冷却时间已更新: {minutes}分钟")
    
    def _generate_alert_id(self) -> str:
        self.alert_counter += 1
        timestamp = datetime.now().strftime("%Y%m%d%H%M%S")
        return f"ALT-{timestamp}-{self.alert_counter:04d}"
    
    def _generate_route_update_id(self) -> str:
        self.route_update_counter += 1
        timestamp = datetime.now().strftime("%Y%m%d%H%M%S")
        return f"RTE-{timestamp}-{self.route_update_counter:04d}"
    
    def _get_congestion_level(self, value: float) -> AlertLevel:
        return AlertLevel.from_congestion(value)
    
    def _should_alert(self, station_name: str, congestion: float, is_prediction: bool) -> bool:
        if congestion < self.alert_thresholds["warning"]:
            return False
        
        alert_key = f"{station_name}_{'pred' if is_prediction else 'curr'}"
        
        if alert_key in self.recent_alerts:
            return False
        
        return True
    
    def _create_alert(self, station_name: str, congestion: float, 
                      is_prediction: bool, target_time: datetime = None) -> Optional[Alert]:
        if not self._should_alert(station_name, congestion, is_prediction):
            return None
        
        alert_level = self._get_congestion_level(congestion)
        
        if alert_level == AlertLevel.INFO:
            return None
        
        if is_prediction:
            alert_type = "prediction"
            time_desc = f"预计在 {target_time.strftime('%H:%M')}" if target_time else "未来"
            message = f"预警: {station_name} {time_desc}拥挤度将达到 {congestion:.1f}"
        else:
            alert_type = "realtime"
            message = f"预警: {station_name} 当前拥挤度已达 {congestion:.1f}"
        
        if alert_level == AlertLevel.WARNING:
            message += " (警告)"
        elif alert_level == AlertLevel.DANGER:
            message += " (危险)"
        elif alert_level == AlertLevel.CRITICAL:
            message += " (严重)"
        
        alert = Alert(
            alert_id=self._generate_alert_id(),
            station_name=station_name,
            alert_level=alert_level,
            alert_type=alert_type,
            message=message,
            congestion_value=congestion,
            predicted=is_prediction,
            target_time=target_time if target_time else datetime.now(),
            created_time=datetime.now()
        )
        
        return alert
    
    def _publish_alert(self, alert: Alert):
        alert_key = f"{alert.station_name}_{'pred' if alert.predicted else 'curr'}"
        self.recent_alerts.add(alert_key)
        
        self.alert_history.append(alert)
        self.active_alerts[alert.alert_id] = alert
        
        for callback in self.alert_subscribers:
            try:
                callback(alert)
            except Exception as e:
                print(f"[预警系统] 订阅者回调错误: {e}")
        
        cooldown_seconds = self.cooldown_minutes * 60
        def remove_from_recent():
            time.sleep(cooldown_seconds)
            if alert_key in self.recent_alerts:
                self.recent_alerts.remove(alert_key)
        
        threading.Thread(target=remove_from_recent, daemon=True).start()
    
    def subscribe_alerts(self, callback: Callable[[Alert], None]):
        if callback not in self.alert_subscribers:
            self.alert_subscribers.append(callback)
            print(f"[预警系统] 新预警订阅者已添加 (总数: {len(self.alert_subscribers)})")
    
    def unsubscribe_alerts(self, callback: Callable):
        if callback in self.alert_subscribers:
            self.alert_subscribers.remove(callback)
    
    def subscribe_route_updates(self, callback: Callable[[RouteUpdate], None]):
        if callback not in self.route_subscribers:
            self.route_subscribers.append(callback)
            print(f"[预警系统] 新路线更新订阅者已添加 (总数: {len(self.route_subscribers)})")
    
    def monitor_realtime_data(self, data_points: List[RealTimeData]):
        if not self.is_monitoring:
            return
        
        for dp in data_points:
            if dp.congestion_index >= self.alert_thresholds["warning"]:
                alert = self._create_alert(
                    station_name=dp.station_name,
                    congestion=dp.congestion_index,
                    is_prediction=False
                )
                
                if alert:
                    print(f"\n[实时预警] {alert.message}")
                    self._publish_alert(alert)
                    self._check_route_impact(dp.station_name, dp.congestion_index)
    
    def check_predictions(self):
        if not self.prediction_manager:
            return
        
        high_risk = self.prediction_manager.find_high_risk_stations(
            threshold=self.alert_thresholds["warning"],
            horizon_hours=self.prediction_horizon
        )
        
        for risk in high_risk:
            alert = self._create_alert(
                station_name=risk["station_name"],
                congestion=risk["predicted_congestion"],
                is_prediction=True,
                target_time=risk["target_time"]
            )
            
            if alert:
                print(f"\n[预测预警] {alert.message}")
                self._publish_alert(alert)
    
    def _check_route_impact(self, station_name: str, congestion: float):
        if not self.path_recommender or not self.monitored_routes:
            return
        
        for route_id, route_info in self.monitored_routes.items():
            path = route_info.get("path", [])
            start = route_info.get("start")
            end = route_info.get("end")
            period = route_info.get("period", "平峰")
            
            if station_name in path:
                print(f"\n[路线影响] 预警站点 {station_name} 在监控路线中")
                self._recalculate_route(route_id, start, end, period, station_name, congestion)
    
    def _recalculate_route(self, route_id: str, start: str, end: str, 
                           period: str, affected_station: str, congestion: float):
        if not self.path_recommender:
            return
        
        original_path = self.monitored_routes.get(route_id, {}).get("path", [])
        
        recommendations = self.path_recommender.recommend_paths(start, end, period)
        
        if "error" in recommendations:
            return
        
        recs = recommendations.get("recommendations", [])
        if not recs:
            return
        
        best_alternative = None
        for rec in recs:
            path = rec["result"]["path"]
            if affected_station not in path:
                best_alternative = rec
                break
        
        if best_alternative is None:
            best_alternative = max(recs, key=lambda x: x["result"]["comfort_score"])
        
        new_path = best_alternative["result"]["path"]
        
        if original_path == new_path:
            return
        
        route_update = RouteUpdate(
            update_id=self._generate_route_update_id(),
            original_path=original_path,
            new_path=new_path,
            reason=f"站点 {affected_station} 拥挤度达到 {congestion:.1f}，已自动推荐更舒适路线",
            affected_stations=[affected_station],
            created_time=datetime.now()
        )
        
        print(f"\n[路线更新] 已自动重新规划路线")
        print(f"  原路线: {' -> '.join(original_path)}")
        print(f"  新路线: {' -> '.join(new_path)}")
        print(f"  原因: {route_update.reason}")
        
        self.monitored_routes[route_id]["path"] = new_path
        self.monitored_routes[route_id]["last_update"] = datetime.now()
        
        for callback in self.route_subscribers:
            try:
                callback(route_update)
            except Exception as e:
                print(f"[预警系统] 路线更新订阅者错误: {e}")
    
    def monitor_route(self, start: str, end: str, path: List[str], period: str = "平峰") -> str:
        route_id = f"ROUTE-{start}-{end}".replace(" ", "_")
        
        self.monitored_routes[route_id] = {
            "start": start,
            "end": end,
            "path": path,
            "period": period,
            "monitoring_since": datetime.now(),
            "last_update": None
        }
        
        print(f"[预警系统] 开始监控路线: {start} -> {end}")
        return route_id
    
    def stop_monitoring_route(self, route_id: str):
        if route_id in self.monitored_routes:
            del self.monitored_routes[route_id]
            print(f"[预警系统] 已停止监控路线: {route_id}")
    
    def _monitor_loop(self):
        print("[预警系统] 监控线程已启动")
        
        prediction_check_interval = 60
        last_prediction_check = time.time() - prediction_check_interval
        
        while self.is_monitoring:
            try:
                current_time = time.time()
                
                if current_time - last_prediction_check >= prediction_check_interval:
                    self.check_predictions()
                    last_prediction_check = current_time
                
                time.sleep(1)
                
            except Exception as e:
                print(f"[预警系统] 监控循环错误: {e}")
                time.sleep(5)
        
        print("[预警系统] 监控线程已停止")
    
    def start_monitoring(self):
        if self.is_monitoring:
            print("[预警系统] 已经在监控中")
            return
        
        self.is_monitoring = True
        
        if self.data_stream:
            self.data_stream.subscribe(self.monitor_realtime_data)
        
        self.monitor_thread = threading.Thread(target=self._monitor_loop, daemon=True)
        self.monitor_thread.start()
        
        print("[预警系统] 监控已启动")
    
    def stop_monitoring(self):
        print("[预警系统] 正在停止监控...")
        self.is_monitoring = False
        
        if self.data_stream:
            self.data_stream.unsubscribe(self.monitor_realtime_data)
        
        if self.monitor_thread:
            self.monitor_thread.join(timeout=5.0)
        
        print("[预警系统] 监控已停止")
    
    def acknowledge_alert(self, alert_id: str) -> bool:
        if alert_id in self.active_alerts:
            alert = self.active_alerts[alert_id]
            alert.acknowledged = True
            alert.acknowledged_time = datetime.now()
            print(f"[预警系统] 预警已确认: {alert_id}")
            return True
        return False
    
    def get_active_alerts(self, level: AlertLevel = None) -> List[Alert]:
        alerts = list(self.active_alerts.values())
        
        if level:
            alerts = [a for a in alerts if a.alert_level == level]
        
        alerts.sort(key=lambda x: x.created_time, reverse=True)
        return alerts
    
    def get_alert_history(self, station_name: str = None, 
                          limit: int = 100) -> List[Alert]:
        alerts = list(self.alert_history)
        
        if station_name:
            alerts = [a for a in alerts if a.station_name == station_name]
        
        alerts.sort(key=lambda x: x.created_time, reverse=True)
        return alerts[:limit]
    
    def get_stats(self) -> Dict:
        return {
            "is_monitoring": self.is_monitoring,
            "active_alerts_count": len(self.active_alerts),
            "alert_history_count": len(self.alert_history),
            "monitored_routes_count": len(self.monitored_routes),
            "thresholds": self.alert_thresholds,
            "cooldown_minutes": self.cooldown_minutes,
            "total_alerts_generated": self.alert_counter,
            "total_route_updates": self.route_update_counter
        }


def create_alert_system(data_stream: RealTimeDataStream = None,
                        prediction_manager: PredictionManager = None,
                        path_recommender = None) -> AlertSystem:
    return AlertSystem(
        data_stream=data_stream,
        prediction_manager=prediction_manager,
        path_recommender=path_recommender
    )


if __name__ == "__main__":
    print("="*60)
    print("动态预警系统测试")
    print("="*60)
    
    from realtime_data_stream import RealTimeDataStream
    from prediction_model import PredictionManager
    
    stream = RealTimeDataStream(update_interval=2)
    predictor = PredictionManager()
    
    test_stations = ["西直门", "国贸", "中关村", "朝阳门", "西单"]
    predictor.train_all_stations(test_stations)
    
    alert_system = create_alert_system(
        data_stream=stream,
        prediction_manager=predictor
    )
    
    alert_system.set_thresholds(warning=60.0, danger=75.0, critical=85.0)
    
    def on_alert(alert: Alert):
        level_emoji = {
            AlertLevel.INFO: "ℹ️",
            AlertLevel.WARNING: "⚠️",
            AlertLevel.DANGER: "🔴",
            AlertLevel.CRITICAL: "🚨"
        }
        
        pred_tag = "[预测]" if alert.predicted else "[实时]"
        print(f"\n{level_emoji.get(alert.alert_level, '')} {pred_tag} {alert.message}")
    
    alert_system.subscribe_alerts(on_alert)
    
    print("\n启动实时数据流和预警监控... (运行15秒)")
    print("-"*60)
    
    stream.start()
    alert_system.start_monitoring()
    
    try:
        for i in range(3):
            time.sleep(5)
            
            if i == 1:
                print("\n" + "-"*60)
                print("系统状态检查")
                print("-"*60)
                
                stats = alert_system.get_stats()
                for key, value in stats.items():
                    print(f"  {key}: {value}")
                
                active = alert_system.get_active_alerts()
                if active:
                    print(f"\n  当前活跃预警: {len(active)}")
                    for a in active[:3]:
                        print(f"    - {a.station_name}: {a.congestion_value:.1f} ({a.alert_level.value})")
    
    except KeyboardInterrupt:
        print("\n用户中断")
    finally:
        alert_system.stop_monitoring()
        stream.stop()
    
    print("\n" + "="*60)
    print("测试完成")
    print("="*60)
