#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
实时数据流模块
==============
模拟高德/百度地图API或地铁官方API的实时数据推送机制

主要功能：
1. 基于历史数据模式生成实时客流数据
2. 支持订阅/推送机制
3. 定时数据更新（模拟真实API轮询）
4. 数据缓冲区和历史记录
"""

import time
import threading
import random
import pandas as pd
import numpy as np
from datetime import datetime, timedelta
from typing import Dict, List, Callable, Optional
from dataclasses import dataclass, field
from collections import deque
import json
import os

from config import LINES_CONFIG, STATION_IMPORTANCE, TIME_PERIODS


@dataclass
class RealTimeData:
    timestamp: datetime
    station_name: str
    entry_flow: int
    exit_flow: int
    total_flow: int
    congestion_index: float
    congestion_level: str
    is_prediction: bool = False
    
    def to_dict(self) -> Dict:
        return {
            "timestamp": self.timestamp.strftime("%Y-%m-%d %H:%M:%S"),
            "station_name": self.station_name,
            "entry_flow": self.entry_flow,
            "exit_flow": self.exit_flow,
            "total_flow": self.total_flow,
            "congestion_index": round(self.congestion_index, 1),
            "congestion_level": self.congestion_level,
            "is_prediction": self.is_prediction
        }


@dataclass
class DataBuffer:
    max_size: int = 1000
    data: deque = field(default_factory=lambda: deque(maxlen=1000))
    latest_by_station: Dict[str, RealTimeData] = field(default_factory=dict)
    
    def add(self, data_point: RealTimeData):
        self.data.append(data_point)
        self.latest_by_station[data_point.station_name] = data_point
    
    def get_latest(self, station_name: str = None) -> Optional[RealTimeData]:
        if station_name:
            return self.latest_by_station.get(station_name)
        if self.data:
            return self.data[-1]
        return None
    
    def get_history(self, station_name: str, last_n: int = 100) -> List[RealTimeData]:
        history = [d for d in self.data if d.station_name == station_name]
        return history[-last_n:] if history else []
    
    def get_all_latest(self) -> List[RealTimeData]:
        return list(self.latest_by_station.values())


class RealTimeDataStream:
    def __init__(self, data_dir: str = "./data", update_interval: int = 5):
        self.data_dir = data_dir
        self.update_interval = update_interval
        
        self.stations = []
        self.station_importance = {}
        self._load_station_info()
        
        self.buffer = DataBuffer(max_size=5000)
        self.subscribers: List[Callable] = []
        
        self.is_running = False
        self.stream_thread: Optional[threading.Thread] = None
        self.current_time = self._get_current_simulation_time()
        
        self.generation_stats = {
            "total_points_generated": 0,
            "start_time": None,
            "updates_count": 0
        }
        
        print(f"实时数据流初始化完成")
        print(f"  - 监控站点数: {len(self.stations)}")
        print(f"  - 更新间隔: {self.update_interval}秒")
    
    def _load_station_info(self):
        for line_name, line_info in LINES_CONFIG.items():
            for station in line_info["stations"]:
                if station not in self.stations:
                    self.stations.append(station)
        
        self.station_importance = STATION_IMPORTANCE.copy()
        for station in self.stations:
            if station not in self.station_importance:
                self.station_importance[station] = random.randint(3, 7)
    
    def _get_current_simulation_time(self) -> datetime:
        now = datetime.now()
        
        base_date = datetime(2024, 1, 15)
        hour = now.hour
        
        if 7 <= hour < 9:
            simulated_hour = random.randint(7, 8)
        elif 9 <= hour < 17:
            simulated_hour = random.randint(10, 16)
        elif 17 <= hour < 19:
            simulated_hour = random.randint(17, 18)
        else:
            simulated_hour = random.randint(19, 22)
        
        return base_date.replace(hour=simulated_hour, minute=now.minute, second=now.second)
    
    def _determine_time_period(self, dt: datetime) -> str:
        hour = dt.hour
        
        if 7 <= hour < 9:
            return "早高峰"
        elif 9 <= hour < 17:
            return "平峰"
        elif 17 <= hour < 19:
            return "晚高峰"
        else:
            return "夜间"
    
    def _get_congestion_factor(self, time_period: str) -> float:
        period_config = TIME_PERIODS.get(time_period, {})
        return period_config.get("congestion_factor", 1.0)
    
    def _generate_data_point(self, station: str, timestamp: datetime) -> RealTimeData:
        importance = self.station_importance.get(station, 5)
        time_period = self._determine_time_period(timestamp)
        congestion_factor = self._get_congestion_factor(time_period)
        
        base_flow = importance * random.randint(300, 1000)
        
        hour = timestamp.hour
        minute = timestamp.minute
        
        time_variation = 1.0
        if time_period == "早高峰":
            time_variation = 0.8 + 0.4 * np.sin((hour - 7) * np.pi / 2 + minute * np.pi / 60)
        elif time_period == "晚高峰":
            time_variation = 0.8 + 0.4 * np.sin((hour - 17) * np.pi / 2 + minute * np.pi / 60)
        
        entry_flow = int(base_flow * congestion_factor * time_variation * random.uniform(0.85, 1.15))
        exit_flow = int(base_flow * congestion_factor * time_variation * random.uniform(0.85, 1.15))
        total_flow = entry_flow + exit_flow
        
        max_possible = importance * 5000
        base_congestion = min(100, (total_flow / max_possible) * 100)
        congestion_index = min(100, base_congestion * congestion_factor)
        congestion_index = max(0, congestion_index + random.uniform(-5, 5))
        
        if congestion_index < 30:
            congestion_level = "畅通"
        elif congestion_index < 60:
            congestion_level = "舒适"
        elif congestion_index < 80:
            congestion_level = "拥挤"
        else:
            congestion_level = "非常拥挤"
        
        return RealTimeData(
            timestamp=timestamp,
            station_name=station,
            entry_flow=entry_flow,
            exit_flow=exit_flow,
            total_flow=total_flow,
            congestion_index=congestion_index,
            congestion_level=congestion_level,
            is_prediction=False
        )
    
    def _generate_batch_update(self) -> List[RealTimeData]:
        timestamp = self._get_current_simulation_time()
        self.current_time = timestamp
        
        data_points = []
        for station in self.stations:
            if random.random() < 0.95:
                data_point = self._generate_data_point(station, timestamp)
                data_points.append(data_point)
        
        random.shuffle(data_points)
        return data_points
    
    def _stream_loop(self):
        print(f"\n[实时数据流] 开始运行，更新间隔: {self.update_interval}秒")
        print(f"[实时数据流] 按 Ctrl+C 或调用 stop() 停止\n")
        
        self.generation_stats["start_time"] = datetime.now()
        
        while self.is_running:
            try:
                data_points = self._generate_batch_update()
                
                for dp in data_points:
                    self.buffer.add(dp)
                
                self.generation_stats["total_points_generated"] += len(data_points)
                self.generation_stats["updates_count"] += 1
                
                self._notify_subscribers(data_points)
                
                if self.generation_stats["updates_count"] % 10 == 0:
                    elapsed = (datetime.now() - self.generation_stats["start_time"]).total_seconds()
                    rate = self.generation_stats["total_points_generated"] / max(elapsed, 1)
                    print(f"[实时数据流] 更新 #{self.generation_stats['updates_count']} | "
                          f"数据点: {len(data_points)} | "
                          f"总计: {self.generation_stats['total_points_generated']} | "
                          f"速率: {rate:.1f}点/秒")
                
                time.sleep(self.update_interval)
                
            except Exception as e:
                print(f"[实时数据流] 错误: {e}")
                import traceback
                traceback.print_exc()
                time.sleep(self.update_interval)
        
        print("[实时数据流] 已停止")
    
    def _notify_subscribers(self, data_points: List[RealTimeData]):
        for callback in self.subscribers:
            try:
                callback(data_points)
            except Exception as e:
                print(f"[实时数据流] 订阅者回调错误: {e}")
    
    def start(self):
        if self.is_running:
            print("[实时数据流] 已经在运行中")
            return
        
        self.is_running = True
        self.stream_thread = threading.Thread(target=self._stream_loop, daemon=True)
        self.stream_thread.start()
    
    def stop(self):
        print("[实时数据流] 正在停止...")
        self.is_running = False
        
        if self.stream_thread:
            self.stream_thread.join(timeout=5.0)
        
        print(f"[实时数据流] 统计:")
        print(f"  - 总更新次数: {self.generation_stats['updates_count']}")
        print(f"  - 总数据点: {self.generation_stats['total_points_generated']}")
    
    def subscribe(self, callback: Callable[[List[RealTimeData]], None]):
        if callback not in self.subscribers:
            self.subscribers.append(callback)
            print(f"[实时数据流] 新订阅者已添加 (总数: {len(self.subscribers)})")
    
    def unsubscribe(self, callback: Callable):
        if callback in self.subscribers:
            self.subscribers.remove(callback)
            print(f"[实时数据流] 订阅者已移除 (总数: {len(self.subscribers)})")
    
    def get_latest_data(self, station_name: str = None) -> Optional[RealTimeData]:
        return self.buffer.get_latest(station_name)
    
    def get_all_latest(self) -> List[RealTimeData]:
        return self.buffer.get_all_latest()
    
    def get_station_history(self, station_name: str, last_n: int = 100) -> pd.DataFrame:
        history = self.buffer.get_history(station_name, last_n)
        if not history:
            return pd.DataFrame()
        
        records = [h.to_dict() for h in history]
        df = pd.DataFrame(records)
        df["timestamp"] = pd.to_datetime(df["timestamp"])
        return df
    
    def get_current_congestion_snapshot(self) -> pd.DataFrame:
        latest_data = self.get_all_latest()
        if not latest_data:
            return pd.DataFrame()
        
        records = []
        for dp in latest_data:
            records.append({
                "station_name": dp.station_name,
                "congestion_index": dp.congestion_index,
                "congestion_level": dp.congestion_level,
                "total_flow": dp.total_flow,
                "timestamp": dp.timestamp
            })
        
        return pd.DataFrame(records)
    
    def get_stats(self) -> Dict:
        elapsed = 0
        if self.generation_stats["start_time"]:
            elapsed = (datetime.now() - self.generation_stats["start_time"]).total_seconds()
        
        return {
            "is_running": self.is_running,
            "update_interval_seconds": self.update_interval,
            "monitored_stations": len(self.stations),
            "buffer_size": len(self.buffer.data),
            "total_points_generated": self.generation_stats["total_points_generated"],
            "updates_count": self.generation_stats["updates_count"],
            "elapsed_seconds": round(elapsed, 1),
            "current_simulation_time": self.current_time.strftime("%Y-%m-%d %H:%M:%S")
        }


class APISimulator:
    def __init__(self, data_stream: RealTimeDataStream):
        self.data_stream = data_stream
    
    def get_realtime_traffic(self, station: str = None) -> Dict:
        if station:
            data = self.data_stream.get_latest_data(station)
            if data:
                return {
                    "status": "success",
                    "data": data.to_dict(),
                    "source": "api.simulated"
                }
            return {"status": "error", "message": f"Station {station} not found"}
        
        all_data = self.data_stream.get_all_latest()
        return {
            "status": "success",
            "count": len(all_data),
            "data": [d.to_dict() for d in all_data],
            "source": "api.simulated"
        }
    
    def get_congestion_map(self) -> Dict:
        snapshot = self.data_stream.get_current_congestion_snapshot()
        
        if snapshot.empty:
            return {"status": "error", "message": "No data available"}
        
        congestion_summary = {
            "畅通": len(snapshot[snapshot["congestion_level"] == "畅通"]),
            "舒适": len(snapshot[snapshot["congestion_level"] == "舒适"]),
            "拥挤": len(snapshot[snapshot["congestion_level"] == "拥挤"]),
            "非常拥挤": len(snapshot[snapshot["congestion_level"] == "非常拥挤"])
        }
        
        avg_congestion = snapshot["congestion_index"].mean()
        
        return {
            "status": "success",
            "timestamp": datetime.now().isoformat(),
            "average_congestion": round(avg_congestion, 1),
            "congestion_distribution": congestion_summary,
            "most_congested": snapshot.nlargest(5, "congestion_index")[
                ["station_name", "congestion_index"]
            ].to_dict("records"),
            "least_congested": snapshot.nsmallest(5, "congestion_index")[
                ["station_name", "congestion_index"]
            ].to_dict("records")
        }


if __name__ == "__main__":
    print("="*60)
    print("实时数据流模块测试")
    print("="*60)
    
    stream = RealTimeDataStream(update_interval=2)
    
    def my_subscriber(data_points):
        if data_points:
            sample = data_points[0]
            print(f"\n[订阅者] 收到 {len(data_points)} 个数据点")
            print(f"  示例: {sample.station_name} - "
                  f"拥挤度: {sample.congestion_index:.1f} ({sample.congestion_level})")
    
    stream.subscribe(my_subscriber)
    
    api = APISimulator(stream)
    
    print("\n启动数据流... (运行10秒后自动停止)")
    stream.start()
    
    try:
        for i in range(5):
            time.sleep(2)
            
            if i == 2:
                print("\n" + "-"*60)
                print("API测试: get_congestion_map()")
                print("-"*60)
                result = api.get_congestion_map()
                if result["status"] == "success":
                    print(f"平均拥挤度: {result['average_congestion']}")
                    print(f"分布: {result['congestion_distribution']}")
                    print(f"最拥挤站点: {[s['station_name'] for s in result['most_congested']]}")
            
            if i == 4:
                print("\n" + "-"*60)
                print("数据流统计")
                print("-"*60)
                stats = stream.get_stats()
                for key, value in stats.items():
                    print(f"  {key}: {value}")
    
    except KeyboardInterrupt:
        print("\n用户中断")
    finally:
        stream.stop()
    
    print("\n" + "="*60)
    print("测试完成")
    print("="*60)
