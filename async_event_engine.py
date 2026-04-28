#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
异步事件驱动引擎
================
实现"异步事件驱动 + 滑动窗口批处理 + 条件触发"的架构

核心特性：
1. 滑动窗口批处理：5秒窗口内数据缓存，一次性处理
2. 异步任务处理：线程池执行耗时任务，不阻塞 GUI
3. 条件触发：仅在满足条件时触发路径重算
4. 事件总线：发布-订阅模式解耦模块

作者：城市脉搏团队
"""

import threading
import time
import queue
from datetime import datetime, timedelta
from dataclasses import dataclass, field
from enum import Enum
from typing import Dict, List, Optional, Callable, Any, Set
from collections import defaultdict, deque
import concurrent.futures
from abc import ABC, abstractmethod


class EventType(Enum):
    DATA_RECEIVED = "data_received"
    WINDOW_CLOSED = "window_closed"
    BATCH_PROCESSING_START = "batch_processing_start"
    BATCH_PROCESSING_COMPLETE = "batch_processing_complete"
    WEIGHT_SIGNIFICANT_CHANGE = "weight_significant_change"
    HIGH_RISK_DETECTED = "high_risk_detected"
    ROUTE_RECALCULATION_NEEDED = "route_recalculation_needed"
    ROUTE_RECALCULATION_COMPLETE = "route_recalculation_complete"
    USER_NOTIFICATION = "user_notification"


@dataclass
class Event:
    event_type: EventType
    timestamp: datetime
    data: Dict[str, Any] = field(default_factory=dict)
    source: str = "unknown"
    
    def to_dict(self) -> Dict:
        return {
            "event_type": self.event_type.value,
            "timestamp": self.timestamp.isoformat(),
            "data": self.data,
            "source": self.source
        }


@dataclass
class DataBatch:
    batch_id: str
    start_time: datetime
    end_time: datetime
    data_points: List[Any]
    station_count: int
    total_points: int
    
    def get_station_aggregates(self) -> Dict[str, Dict]:
        aggregates = defaultdict(lambda: {
            "values": [],
            "timestamps": [],
            "min": float('inf'),
            "max": float('-inf'),
            "sum": 0.0,
            "count": 0
        })
        
        for dp in self.data_points:
            station = getattr(dp, 'station_name', 'unknown')
            congestion = getattr(dp, 'congestion_index', 50.0)
            ts = getattr(dp, 'timestamp', datetime.now())
            
            agg = aggregates[station]
            agg["values"].append(congestion)
            agg["timestamps"].append(ts)
            agg["min"] = min(agg["min"], congestion)
            agg["max"] = max(agg["max"], congestion)
            agg["sum"] += congestion
            agg["count"] += 1
        
        result = {}
        for station, agg in aggregates.items():
            result[station] = {
                "min": agg["min"],
                "max": agg["max"],
                "avg": agg["sum"] / agg["count"] if agg["count"] > 0 else 50.0,
                "count": agg["count"],
                "latest": agg["values"][-1] if agg["values"] else 50.0,
                "trend": self._calculate_trend(agg["values"])
            }
        
        return result
    
    def _calculate_trend(self, values: List[float]) -> str:
        if len(values) < 2:
            return "stable"
        
        first_half = values[:len(values)//2]
        second_half = values[len(values)//2:]
        
        first_avg = sum(first_half) / len(first_half)
        second_avg = sum(second_half) / len(second_half)
        
        diff = second_avg - first_avg
        
        if diff > 10:
            return "rising_rapidly"
        elif diff > 5:
            return "rising"
        elif diff < -10:
            return "falling_rapidly"
        elif diff < -5:
            return "falling"
        else:
            return "stable"


class EventBus:
    
    def __init__(self):
        self._subscribers: Dict[EventType, List[Callable[[Event], None]]] = defaultdict(list)
        self._global_subscribers: List[Callable[[Event], None]] = []
        self._lock = threading.RLock()
        self._event_history: deque = deque(maxlen=1000)
        
    def subscribe(self, event_type: EventType, callback: Callable[[Event], None]):
        with self._lock:
            if callback not in self._subscribers[event_type]:
                self._subscribers[event_type].append(callback)
                
    def subscribe_all(self, callback: Callable[[Event], None]):
        with self._lock:
            if callback not in self._global_subscribers:
                self._global_subscribers.append(callback)
                
    def unsubscribe(self, event_type: EventType, callback: Callable[[Event], None]):
        with self._lock:
            if callback in self._subscribers[event_type]:
                self._subscribers[event_type].remove(callback)
                
    def publish(self, event: Event):
        with self._lock:
            self._event_history.append(event)
            
            callbacks = list(self._subscribers.get(event.event_type, []))
            global_callbacks = list(self._global_subscribers)
            
        for callback in callbacks:
            try:
                callback(event)
            except Exception as e:
                print(f"[EventBus] 订阅者回调错误: {e}")
                
        for callback in global_callbacks:
            try:
                callback(event)
            except Exception as e:
                print(f"[EventBus] 全局订阅者回调错误: {e}")
                
    def publish_async(self, event: Event, executor: concurrent.futures.ThreadPoolExecutor = None):
        if executor:
            executor.submit(self.publish, event)
        else:
            threading.Thread(target=self.publish, args=(event,), daemon=True).start()
            
    def get_recent_events(self, event_type: EventType = None, limit: int = 100) -> List[Event]:
        with self._lock:
            events = list(self._event_history)
            
        if event_type:
            events = [e for e in events if e.event_type == event_type]
            
        return events[-limit:] if limit > 0 else events


class SlidingWindowManager:
    
    def __init__(self, 
                 window_duration_seconds: float = 5.0,
                 min_points_per_window: int = 1,
                 event_bus: EventBus = None):
        self.window_duration = window_duration_seconds
        self.min_points_per_window = min_points_per_window
        self.event_bus = event_bus
        
        self._current_window_data: List[Any] = []
        self._window_start_time: Optional[datetime] = None
        self._lock = threading.RLock()
        
        self._window_counter = 0
        self._is_running = False
        self._monitor_thread: Optional[threading.Thread] = None
        
        self._window_closed_callbacks: List[Callable[[DataBatch], None]] = []
        
    def add_data_point(self, data_point: Any) -> bool:
        with self._lock:
            if self._window_start_time is None:
                self._window_start_time = datetime.now()
                
            self._current_window_data.append(data_point)
            
            elapsed = (datetime.now() - self._window_start_time).total_seconds()
            
            if elapsed >= self.window_duration:
                self._close_window()
                return True
                
            return False
            
    def _close_window(self):
        if len(self._current_window_data) < self.min_points_per_window:
            return
            
        self._window_counter += 1
        
        end_time = datetime.now()
        
        batch = DataBatch(
            batch_id=f"BATCH-{self._window_counter:06d}",
            start_time=self._window_start_time,
            end_time=end_time,
            data_points=list(self._current_window_data),
            station_count=len(set(getattr(dp, 'station_name', 'unknown') 
                                    for dp in self._current_window_data)),
            total_points=len(self._current_window_data)
        )
        
        for callback in self._window_closed_callbacks:
            try:
                callback(batch)
            except Exception as e:
                print(f"[SlidingWindow] 窗口关闭回调错误: {e}")
                
        if self.event_bus:
            event = Event(
                event_type=EventType.WINDOW_CLOSED,
                timestamp=datetime.now(),
                data={"batch": batch},
                source="SlidingWindowManager"
            )
            self.event_bus.publish(event)
            
        self._current_window_data.clear()
        self._window_start_time = None
        
    def on_window_closed(self, callback: Callable[[DataBatch], None]):
        if callback not in self._window_closed_callbacks:
            self._window_closed_callbacks.append(callback)
            
    def start(self):
        if self._is_running:
            return
            
        self._is_running = True
        self._monitor_thread = threading.Thread(target=self._monitor_loop, daemon=True)
        self._monitor_thread.start()
        
    def stop(self):
        self._is_running = False
        if self._monitor_thread:
            self._monitor_thread.join(timeout=2.0)
            
    def _monitor_loop(self):
        while self._is_running:
            try:
                with self._lock:
                    if self._window_start_time:
                        elapsed = (datetime.now() - self._window_start_time).total_seconds()
                        if elapsed >= self.window_duration and self._current_window_data:
                            self._close_window()
                            
                time.sleep(0.1)
                
            except Exception as e:
                print(f"[SlidingWindow] 监控循环错误: {e}")
                time.sleep(1.0)
                
    def get_current_window_stats(self) -> Dict:
        with self._lock:
            if not self._window_start_time:
                return {"status": "empty"}
                
            elapsed = (datetime.now() - self._window_start_time).total_seconds()
            
            return {
                "status": "active",
                "elapsed_seconds": round(elapsed, 2),
                "window_duration": self.window_duration,
                "points_collected": len(self._current_window_data),
                "completion_percent": round(min(100, elapsed / self.window_duration * 100), 1)
            }


class WeightChangeDetector:
    
    def __init__(self, 
                 significant_change_threshold: float = 15.0,
                 change_rate_threshold: float = 0.3,
                 history_size: int = 20):
        self.significant_change_threshold = significant_change_threshold
        self.change_rate_threshold = change_rate_threshold
        self.history_size = history_size
        
        self._weight_history: Dict[str, deque] = defaultdict(
            lambda: deque(maxlen=history_size)
        )
        self._baseline_weights: Dict[str, float] = {}
        
    def update_weight(self, station: str, current_weight: float) -> Dict:
        history = self._weight_history[station]
        
        if station not in self._baseline_weights and history:
            self._baseline_weights[station] = sum(history) / len(history)
            
        result = {
            "station": station,
            "current_weight": current_weight,
            "has_significant_change": False,
            "change_details": None
        }
        
        if history:
            previous = history[-1]
            absolute_change = current_weight - previous
            relative_change = abs(absolute_change) / max(abs(previous), 1.0)
            
            baseline = self._baseline_weights.get(station, previous)
            from_baseline_change = current_weight - baseline
            
            is_significant = (
                abs(absolute_change) >= self.significant_change_threshold or
                relative_change >= self.change_rate_threshold or
                abs(from_baseline_change) >= self.significant_change_threshold * 1.5
            )
            
            result.update({
                "previous_weight": previous,
                "baseline_weight": baseline,
                "absolute_change": absolute_change,
                "relative_change": relative_change,
                "from_baseline_change": from_baseline_change,
                "has_significant_change": is_significant,
                "direction": "rising" if absolute_change > 0 else "falling" if absolute_change < 0 else "stable",
                "change_details": {
                    "absolute_threshold_met": abs(absolute_change) >= self.significant_change_threshold,
                    "relative_threshold_met": relative_change >= self.change_rate_threshold,
                    "baseline_threshold_met": abs(from_baseline_change) >= self.significant_change_threshold * 1.5
                }
            })
            
        history.append(current_weight)
        
        return result
        
    def update_weights_batch(self, weights: Dict[str, float]) -> Dict[str, Dict]:
        results = {}
        stations_with_significant_change = []
        
        for station, weight in weights.items():
            result = self.update_weight(station, weight)
            results[station] = result
            
            if result["has_significant_change"]:
                stations_with_significant_change.append(station)
                
        return {
            "all_results": results,
            "stations_with_significant_change": stations_with_significant_change,
            "significant_change_count": len(stations_with_significant_change)
        }
        
    def get_weight_trend(self, station: str) -> Dict:
        history = list(self._weight_history.get(station, []))
        
        if len(history) < 2:
            return {"trend": "insufficient_data", "history_length": len(history)}
            
        recent = history[-5:] if len(history) >= 5 else history
        
        first = recent[0]
        last = recent[-1]
        
        change = last - first
        
        if change > 10:
            trend = "strong_uptrend"
        elif change > 5:
            trend = "uptrend"
        elif change < -10:
            trend = "strong_downtrend"
        elif change < -5:
            trend = "downtrend"
        else:
            trend = "stable"
            
        return {
            "trend": trend,
            "change": change,
            "history_length": len(history),
            "recent_values": recent,
            "baseline": self._baseline_weights.get(station)
        }
        
    def reset_station(self, station: str):
        if station in self._weight_history:
            self._weight_history[station].clear()
        if station in self._baseline_weights:
            del self._baseline_weights[station]


class RouteRecalculationTrigger:
    
    def __init__(self,
                 congestion_threshold: float = 70.0,
                 significant_weight_change: float = 15.0,
                 cooldown_seconds: float = 60.0,
                 min_interval_between_recalcs: float = 30.0):
        self.congestion_threshold = congestion_threshold
        self.significant_weight_change = significant_weight_change
        self.cooldown_seconds = cooldown_seconds
        self.min_interval_between_recalcs = min_interval_between_recalcs
        
        self._last_recalculation_time: Optional[datetime] = None
        self._recalculation_count = 0
        self._cooldown_active = False
        self._lock = threading.RLock()
        
    def should_recalculate(self,
                            monitored_route_exists: bool,
                            high_risk_stations: List[str] = None,
                            significant_change_stations: List[str] = None,
                            current_weights: Dict[str, float] = None,
                            route_path: List[str] = None) -> Dict:
        result = {
            "should_recalculate": False,
            "reason": None,
            "details": {},
            "in_cooldown": False,
            "cooldown_remaining": 0.0
        }
        
        with self._lock:
            if not monitored_route_exists:
                result["reason"] = "no_monitored_route"
                return result
                
            if self._last_recalculation_time:
                elapsed = (datetime.now() - self._last_recalculation_time).total_seconds()
                
                if elapsed < self.min_interval_between_recalcs:
                    result["in_cooldown"] = True
                    result["cooldown_remaining"] = self.min_interval_between_recalcs - elapsed
                    result["reason"] = "too_soon_since_last_recalc"
                    return result
                    
            high_risk_stations = high_risk_stations or []
            significant_change_stations = significant_change_stations or []
            route_path = route_path or []
            
            route_high_risk = []
            route_significant_change = []
            
            if route_path:
                for station in high_risk_stations:
                    if station in route_path:
                        route_high_risk.append(station)
                        
                for station in significant_change_stations:
                    if station in route_path:
                        route_significant_change.append(station)
                        
            reasons = []
            details = {}
            
            if route_high_risk:
                reasons.append("high_risk_stations_in_route")
                details["high_risk_stations"] = route_high_risk
                
            if route_significant_change:
                reasons.append("significant_weight_change_in_route")
                details["significant_change_stations"] = route_significant_change
                
            if current_weights and route_path:
                for station in route_path:
                    if station in current_weights:
                        weight = current_weights[station]
                        if weight >= self.congestion_threshold:
                            if station not in route_high_risk:
                                route_high_risk.append(station)
                                if "high_risk_stations_in_route" not in reasons:
                                    reasons.append("high_risk_stations_in_route")
                                    details["high_risk_stations"] = route_high_risk
                                    
            if reasons:
                result["should_recalculate"] = True
                result["reason"] = " | ".join(reasons)
                result["details"] = details
                
        return result
        
    def record_recalculation(self):
        with self._lock:
            self._last_recalculation_time = datetime.now()
            self._recalculation_count += 1
            
    def get_stats(self) -> Dict:
        with self._lock:
            elapsed_since_last = None
            if self._last_recalculation_time:
                elapsed_since_last = (datetime.now() - self._last_recalculation_time).total_seconds()
                
            return {
                "total_recalculations": self._recalculation_count,
                "last_recalculation_time": self._last_recalculation_time.isoformat() if self._last_recalculation_time else None,
                "elapsed_since_last_recalc_seconds": elapsed_since_last,
                "min_interval_seconds": self.min_interval_between_recalcs,
                "cooldown_seconds": self.cooldown_seconds,
                "congestion_threshold": self.congestion_threshold
            }
            
    def reset(self):
        with self._lock:
            self._last_recalculation_time = None
            self._recalculation_count = 0


class AsyncBatchProcessor:
    
    def __init__(self, 
                 max_workers: int = 4,
                 event_bus: EventBus = None):
        self.max_workers = max_workers
        self.event_bus = event_bus
        
        self._executor: Optional[concurrent.futures.ThreadPoolExecutor] = None
        self._task_counter = 0
        self._active_tasks: Dict[int, concurrent.futures.Future] = {}
        self._completed_tasks: deque = deque(maxlen=100)
        self._lock = threading.RLock()
        
        self._task_callbacks: Dict[str, List[Callable]] = defaultdict(list)
        
    def start(self):
        if self._executor is None:
            self._executor = concurrent.futures.ThreadPoolExecutor(
                max_workers=self.max_workers,
                thread_name_prefix="AsyncBatch-"
            )
            
    def stop(self, wait: bool = True):
        if self._executor:
            self._executor.shutdown(wait=wait)
            self._executor = None
            
    def submit_task(self, 
                     task_func: Callable,
                     task_name: str = "unknown",
                     *args, **kwargs) -> int:
        if not self._executor:
            self.start()
            
        with self._lock:
            self._task_counter += 1
            task_id = self._task_counter
            
        def wrapped_task():
            start_time = time.time()
            try:
                if self.event_bus:
                    event = Event(
                        event_type=EventType.BATCH_PROCESSING_START,
                        timestamp=datetime.now(),
                        data={"task_id": task_id, "task_name": task_name},
                        source="AsyncBatchProcessor"
                    )
                    self.event_bus.publish(event)
                    
                result = task_func(*args, **kwargs)
                
                elapsed = time.time() - start_time
                
                task_result = {
                    "task_id": task_id,
                    "task_name": task_name,
                    "success": True,
                    "result": result,
                    "elapsed_seconds": elapsed,
                    "completed_at": datetime.now()
                }
                
                with self._lock:
                    self._completed_tasks.append(task_result)
                    if task_id in self._active_tasks:
                        del self._active_tasks[task_id]
                        
                if self.event_bus:
                    event = Event(
                        event_type=EventType.BATCH_PROCESSING_COMPLETE,
                        timestamp=datetime.now(),
                        data=task_result,
                        source="AsyncBatchProcessor"
                    )
                    self.event_bus.publish(event)
                    
                self._invoke_callbacks(task_name, task_result)
                
                return task_result
                
            except Exception as e:
                elapsed = time.time() - start_time
                
                task_result = {
                    "task_id": task_id,
                    "task_name": task_name,
                    "success": False,
                    "error": str(e),
                    "elapsed_seconds": elapsed,
                    "completed_at": datetime.now()
                }
                
                with self._lock:
                    self._completed_tasks.append(task_result)
                    if task_id in self._active_tasks:
                        del self._active_tasks[task_id]
                        
                print(f"[AsyncBatch] 任务执行错误: {task_name}: {e}")
                return task_result
                
        future = self._executor.submit(wrapped_task)
        
        with self._lock:
            self._active_tasks[task_id] = future
            
        return task_id
        
    def on_task_complete(self, task_name: str, callback: Callable):
        with self._lock:
            if callback not in self._task_callbacks[task_name]:
                self._task_callbacks[task_name].append(callback)
                
    def _invoke_callbacks(self, task_name: str, result: Dict):
        with self._lock:
            callbacks = list(self._task_callbacks.get(task_name, []))
            global_callbacks = list(self._task_callbacks.get("*", []))
            
        for callback in callbacks + global_callbacks:
            try:
                callback(result)
            except Exception as e:
                print(f"[AsyncBatch] 任务回调错误: {e}")
                
    def get_task_status(self, task_id: int) -> Optional[Dict]:
        with self._lock:
            if task_id in self._active_tasks:
                return {
                    "task_id": task_id,
                    "status": "running",
                    "completed": False
                }
                
            for task in self._completed_tasks:
                if task.get("task_id") == task_id:
                    return {
                        "task_id": task_id,
                        "status": "completed" if task.get("success") else "failed",
                        "completed": True,
                        "result": task
                    }
                    
        return None
        
    def get_stats(self) -> Dict:
        with self._lock:
            return {
                "active_tasks_count": len(self._active_tasks),
                "completed_tasks_count": len(self._completed_tasks),
                "total_tasks_submitted": self._task_counter,
                "max_workers": self.max_workers
            }


class AsyncEventEngine:
    
    def __init__(self,
                 window_duration_seconds: float = 5.0,
                 congestion_threshold: float = 70.0,
                 significant_change_threshold: float = 15.0,
                 max_workers: int = 4):
        self.event_bus = EventBus()
        
        self.window_manager = SlidingWindowManager(
            window_duration_seconds=window_duration_seconds,
            event_bus=self.event_bus
        )
        
        self.weight_detector = WeightChangeDetector(
            significant_change_threshold=significant_change_threshold
        )
        
        self.route_trigger = RouteRecalculationTrigger(
            congestion_threshold=congestion_threshold,
            significant_weight_change=significant_change_threshold
        )
        
        self.batch_processor = AsyncBatchProcessor(
            max_workers=max_workers,
            event_bus=self.event_bus
        )
        
        self._data_handlers: Dict[str, Callable] = {}
        self._is_running = False
        
        self._setup_internal_subscriptions()
        
    def _setup_internal_subscriptions(self):
        self.event_bus.subscribe(
            EventType.WINDOW_CLOSED,
            self._on_window_closed
        )
        
    def _on_window_closed(self, event: Event):
        batch = event.data.get("batch")
        if not batch:
            return
            
        if "batch_training" in self._data_handlers:
            handler = self._data_handlers["batch_training"]
            self.batch_processor.submit_task(
                lambda: handler(batch),
                task_name="batch_training"
            )
            
        if "weight_update" in self._data_handlers:
            handler = self._data_handlers["weight_update"]
            self.batch_processor.submit_task(
                lambda: handler(batch),
                task_name="weight_update"
            )
            
    def register_handler(self, handler_type: str, handler: Callable):
        self._data_handlers[handler_type] = handler
        
    def submit_data(self, data_point: Any):
        window_closed = self.window_manager.add_data_point(data_point)
        
        event = Event(
            event_type=EventType.DATA_RECEIVED,
            timestamp=datetime.now(),
            data={"data_point": data_point, "window_closed": window_closed},
            source="AsyncEventEngine"
        )
        self.event_bus.publish(event)
        
        return window_closed
        
    def check_and_trigger_route_recalculation(self,
                                                monitored_route_exists: bool,
                                                high_risk_stations: List[str] = None,
                                                current_weights: Dict[str, float] = None,
                                                route_path: List[str] = None) -> Dict:
        significant_changes = []
        if current_weights:
            change_result = self.weight_detector.update_weights_batch(current_weights)
            significant_changes = change_result.get("stations_with_significant_change", [])
            
            if significant_changes:
                event = Event(
                    event_type=EventType.WEIGHT_SIGNIFICANT_CHANGE,
                    timestamp=datetime.now(),
                    data={
                        "stations": significant_changes,
                        "change_details": change_result
                    },
                    source="AsyncEventEngine"
                )
                self.event_bus.publish(event)
                
        high_risk = high_risk_stations or []
        if high_risk:
            event = Event(
                event_type=EventType.HIGH_RISK_DETECTED,
                timestamp=datetime.now(),
                data={"stations": high_risk},
                source="AsyncEventEngine"
            )
            self.event_bus.publish(event)
            
        trigger_result = self.route_trigger.should_recalculate(
            monitored_route_exists=monitored_route_exists,
            high_risk_stations=high_risk,
            significant_change_stations=significant_changes,
            current_weights=current_weights,
            route_path=route_path
        )
        
        if trigger_result["should_recalculate"]:
            event = Event(
                event_type=EventType.ROUTE_RECALCULATION_NEEDED,
                timestamp=datetime.now(),
                data=trigger_result,
                source="AsyncEventEngine"
            )
            self.event_bus.publish(event)
            
        return trigger_result
        
    def record_route_recalculation(self):
        self.route_trigger.record_recalculation()
        
        event = Event(
            event_type=EventType.ROUTE_RECALCULATION_COMPLETE,
            timestamp=datetime.now(),
            data=self.route_trigger.get_stats(),
            source="AsyncEventEngine"
        )
        self.event_bus.publish(event)
        
    def start(self):
        if self._is_running:
            return
            
        self._is_running = True
        self.window_manager.start()
        self.batch_processor.start()
        
    def stop(self):
        self._is_running = False
        self.window_manager.stop()
        self.batch_processor.stop()
        
    def get_stats(self) -> Dict:
        return {
            "is_running": self._is_running,
            "window_manager": self.window_manager.get_current_window_stats(),
            "weight_detector": {
                "monitored_stations": len(self.weight_detector._weight_history)
            },
            "route_trigger": self.route_trigger.get_stats(),
            "batch_processor": self.batch_processor.get_stats(),
            "event_bus": {
                "recent_events_count": len(self.event_bus._event_history)
            }
        }
        
    def subscribe(self, event_type: EventType, callback: Callable[[Event], None]):
        self.event_bus.subscribe(event_type, callback)
        
    def subscribe_all(self, callback: Callable[[Event], None]):
        self.event_bus.subscribe_all(callback)
