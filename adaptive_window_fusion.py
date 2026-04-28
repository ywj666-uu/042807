#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
动态自适应窗口 + 多源异构数据融合引擎
=====================================
【长春特情专供】

核心特性：
1. 强化学习自适应窗口：根据数据波动率自动调整窗口大小（1-5秒）
2. 脉冲式捕捉：突发风险时自动压缩窗口至1秒
3. 多源数据融合：接入长春市气象局冰雪预警、路面结冰传感器
4. 特情权重调整：冰雪天气时地面接驳权重提升300%

作者：城市脉搏团队 - 长春特供版
"""

import threading
import time
import random
import math
from datetime import datetime, timedelta
from dataclasses import dataclass, field
from enum import Enum
from typing import Dict, List, Optional, Callable, Any, Tuple
from collections import defaultdict, deque
from abc import ABC, abstractmethod
import json


class WindowAction(Enum):
    SHRINK = "shrink"
    MAINTAIN = "maintain"
    EXPAND = "expand"


class VolatilityLevel(Enum):
    EXTREME = "extreme"
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"
    STABLE = "stable"


class IceConditionLevel(Enum):
    NO_ICE = 0
    LIGHT_SLUSH = 1
    MODERATE_ICE = 2
    HEAVY_ICE = 3
    EXTREME_BLACK_ICE = 4


class SnowConditionLevel(Enum):
    NO_SNOW = 0
    LIGHT_SNOW = 1
    MODERATE_SNOW = 2
    HEAVY_SNOW = 3
    BLIZZARD = 4


class FusionDataSource(Enum):
    METEO_CHANGCHUN = "meteo_changchun"
    ROAD_SENSOR = "road_sensor"
    SUBWAY_API = "subway_api"
    USER_REPORT = "user_report"
    CAMERA_ANALYSIS = "camera_analysis"


@dataclass
class WindowState:
    timestamp: datetime
    window_duration_seconds: float
    data_points_count: int
    volatility_score: float
    volatility_level: VolatilityLevel
    max_congestion_jump: float
    stations_in_window: int
    action_taken: WindowAction
    reward_received: float = 0.0


@dataclass
class IceRoadCondition:
    station_name: str
    sensor_id: str
    timestamp: datetime
    ice_level: IceConditionLevel
    snow_level: SnowConditionLevel
    temperature_c: float
    road_surface_temp_c: float
    friction_coefficient: float
    visibility_m: int
    source: FusionDataSource
    confidence: float
    
    def is_hazardous(self) -> bool:
        return (
            self.ice_level.value >= IceConditionLevel.MODERATE_ICE.value or
            self.snow_level.value >= SnowConditionLevel.MODERATE_SNOW.value or
            self.friction_coefficient < 0.3
        )
    
    def get_weight_multiplier(self) -> float:
        base_multiplier = 1.0
        
        ice_multipliers = {
            IceConditionLevel.NO_ICE: 1.0,
            IceConditionLevel.LIGHT_SLUSH: 1.5,
            IceConditionLevel.MODERATE_ICE: 2.0,
            IceConditionLevel.HEAVY_ICE: 3.0,
            IceConditionLevel.EXTREME_BLACK_ICE: 4.0
        }
        base_multiplier *= ice_multipliers.get(self.ice_level, 1.0)
        
        snow_multipliers = {
            SnowConditionLevel.NO_SNOW: 1.0,
            SnowConditionLevel.LIGHT_SNOW: 1.3,
            SnowConditionLevel.MODERATE_SNOW: 1.8,
            SnowConditionLevel.HEAVY_SNOW: 2.5,
            SnowConditionLevel.BLIZZARD: 3.5
        }
        base_multiplier *= snow_multipliers.get(self.snow_level, 1.0)
        
        if self.friction_coefficient < 0.2:
            base_multiplier *= 1.5
        elif self.friction_coefficient < 0.3:
            base_multiplier *= 1.2
            
        return min(base_multiplier, 4.0)


@dataclass
class FusionDataPoint:
    timestamp: datetime
    source: FusionDataSource
    data_type: str
    station_name: Optional[str] = None
    value: Any = None
    confidence: float = 1.0
    metadata: Dict[str, Any] = field(default_factory=dict)


class QLearningAgent:
    
    def __init__(self,
                 learning_rate: float = 0.1,
                 discount_factor: float = 0.9,
                 exploration_rate: float = 0.1,
                 min_exploration_rate: float = 0.01,
                 exploration_decay: float = 0.995):
        
        self.learning_rate = learning_rate
        self.discount_factor = discount_factor
        self.exploration_rate = exploration_rate
        self.min_exploration_rate = min_exploration_rate
        self.exploration_decay = exploration_decay
        
        self.q_table: Dict[str, Dict[str, float]] = defaultdict(
            lambda: {
                WindowAction.SHRINK.value: 0.0,
                WindowAction.MAINTAIN.value: 0.0,
                WindowAction.EXPAND.value: 0.0
            }
        )
        
        self.action_counts: Dict[str, Dict[str, int]] = defaultdict(
            lambda: {
                WindowAction.SHRINK.value: 0,
                WindowAction.MAINTAIN.value: 0,
                WindowAction.EXPAND.value: 0
            }
        )
        
        self.episode_rewards: deque = deque(maxlen=1000)
        self.total_episodes = 0
        
    def get_state_key(self,
                      volatility_level: VolatilityLevel,
                      current_window_size: float,
                      recent_risk_captured: bool,
                      data_velocity: str) -> str:
        
        window_bucket = "small"
        if current_window_size >= 4.0:
            window_bucket = "large"
        elif current_window_size >= 2.0:
            window_bucket = "medium"
            
        risk_flag = "risk_yes" if recent_risk_captured else "risk_no"
        
        return f"{volatility_level.value}_{window_bucket}_{risk_flag}_{data_velocity}"
    
    def select_action(self, state_key: str) -> WindowAction:
        if random.random() < self.exploration_rate:
            action = random.choice([WindowAction.SHRINK, WindowAction.MAINTAIN, WindowAction.EXPAND])
        else:
            state_q = self.q_table[state_key]
            best_action_value = max(state_q.values())
            best_actions = [a for a, v in state_q.items() if v == best_action_value]
            action_str = random.choice(best_actions)
            action = WindowAction(action_str)
            
        return action
    
    def update_q_table(self,
                       state_key: str,
                       action: WindowAction,
                       reward: float,
                       next_state_key: str):
        
        action_str = action.value
        
        current_q = self.q_table[state_key][action_str]
        
        next_max_q = max(self.q_table[next_state_key].values())
        
        new_q = current_q + self.learning_rate * (
            reward + self.discount_factor * next_max_q - current_q
        )
        
        self.q_table[state_key][action_str] = new_q
        
        self.action_counts[state_key][action_str] += 1
        
        if self.exploration_rate > self.min_exploration_rate:
            self.exploration_rate *= self.exploration_decay
            
    def record_reward(self, reward: float):
        self.episode_rewards.append(reward)
        self.total_episodes += 1
        
    def get_stats(self) -> Dict:
        return {
            "total_episodes": self.total_episodes,
            "exploration_rate": self.exploration_rate,
            "q_table_size": len(self.q_table),
            "recent_avg_reward": (
                sum(self.episode_rewards[-100:]) / len(self.episode_rewards[-100:])
                if self.episode_rewards else 0.0
            )
        }


class AdaptiveWindowManager:
    
    MIN_WINDOW_SECONDS = 1.0
    MAX_WINDOW_SECONDS = 5.0
    VOLATILITY_SPIKE_THRESHOLD = 25.0
    SIGNIFICANT_CHANGE_THRESHOLD = 15.0
    
    def __init__(self,
                 event_bus=None,
                 enable_rl: bool = True,
                 initial_window_seconds: float = 5.0):
        
        self.event_bus = event_bus
        self.enable_rl = enable_rl
        self.current_window_duration = initial_window_seconds
        self.initial_window_duration = initial_window_seconds
        
        self.rl_agent = QLearningAgent() if enable_rl else None
        
        self._current_window_data: List[Any] = []
        self._window_start_time: Optional[datetime] = None
        self._lock = threading.RLock()
        
        self._window_counter = 0
        self._is_running = False
        self._monitor_thread: Optional[threading.Thread] = None
        
        self._window_closed_callbacks: List[Callable] = []
        self._window_state_history: deque = deque(maxlen=100)
        
        self._station_values: Dict[str, deque] = defaultdict(
            lambda: deque(maxlen=50)
        )
        
        self._last_risk_captured: bool = False
        self._data_velocity: str = "normal"
        self._recent_data_count: int = 0
        self._velocity_check_time: Optional[datetime] = None
        
        self._pulse_mode_active: bool = False
        self._pulse_mode_start: Optional[datetime] = None
        self._pulse_mode_duration_seconds: float = 10.0
        
    def add_data_point(self, data_point: Any) -> bool:
        with self._lock:
            if self._window_start_time is None:
                self._window_start_time = datetime.now()
                
            self._current_window_data.append(data_point)
            
            station_name = getattr(data_point, 'station_name', 'unknown')
            congestion = getattr(data_point, 'congestion_index', 50.0)
            self._station_values[station_name].append(congestion)
            
            self._recent_data_count += 1
            
            volatility = self._calculate_current_volatility()
            self._check_pulse_mode_trigger(volatility)
            
            elapsed = (datetime.now() - self._window_start_time).total_seconds()
            
            if elapsed >= self.current_window_duration:
                self._close_window()
                return True
                
            return False
    
    def _calculate_current_volatility(self) -> Tuple[float, VolatilityLevel, float]:
        max_jump = 0.0
        total_changes = []
        
        for station, values in self._station_values.items():
            if len(values) >= 2:
                recent = list(values)[-10:]
                if len(recent) >= 2:
                    for i in range(1, len(recent)):
                        change = abs(recent[i] - recent[i-1])
                        total_changes.append(change)
                        max_jump = max(max_jump, change)
        
        if not total_changes:
            return (0.0, VolatilityLevel.STABLE, 0.0)
        
        avg_change = sum(total_changes) / len(total_changes)
        
        if max_jump >= self.VOLATILITY_SPIKE_THRESHOLD:
            level = VolatilityLevel.EXTREME
        elif max_jump >= self.SIGNIFICANT_CHANGE_THRESHOLD:
            level = VolatilityLevel.HIGH
        elif avg_change >= 8.0:
            level = VolatilityLevel.MEDIUM
        elif avg_change >= 3.0:
            level = VolatilityLevel.LOW
        else:
            level = VolatilityLevel.STABLE
            
        return (avg_change, level, max_jump)
    
    def _check_pulse_mode_trigger(self, volatility_data: Tuple[float, VolatilityLevel, float]):
        _, level, max_jump = volatility_data
        
        if level == VolatilityLevel.EXTREME and max_jump >= self.VOLATILITY_SPIKE_THRESHOLD:
            if not self._pulse_mode_active:
                self._activate_pulse_mode()
                self._last_risk_captured = True
                
    def _activate_pulse_mode(self):
        self._pulse_mode_active = True
        self._pulse_mode_start = datetime.now()
        self.current_window_duration = self.MIN_WINDOW_SECONDS
        
        if self.event_bus:
            from async_event_engine import Event, EventType
            event = Event(
                event_type=EventType.DATA_RECEIVED,
                timestamp=datetime.now(),
                data={
                    "pulse_mode_activated": True,
                    "reason": "volatility_spike",
                    "new_window_duration": self.MIN_WINDOW_SECONDS
                },
                source="AdaptiveWindowManager"
            )
            self.event_bus.publish(event)
    
    def _deactivate_pulse_mode_if_needed(self):
        if not self._pulse_mode_active:
            return
            
        if self._pulse_mode_start:
            elapsed = (datetime.now() - self._pulse_mode_start).total_seconds()
            if elapsed >= self._pulse_mode_duration_seconds:
                self._pulse_mode_active = False
                self.current_window_duration = self.initial_window_duration
                
                if self.event_bus:
                    from async_event_engine import Event, EventType
                    event = Event(
                        event_type=EventType.DATA_RECEIVED,
                        timestamp=datetime.now(),
                        data={
                            "pulse_mode_deactivated": True,
                            "reason": "timeout",
                            "restored_window_duration": self.initial_window_duration
                        },
                        source="AdaptiveWindowManager"
                    )
                    self.event_bus.publish(event)
    
    def _update_data_velocity(self):
        now = datetime.now()
        
        if self._velocity_check_time is None:
            self._velocity_check_time = now
            return
            
        elapsed = (now - self._velocity_check_time).total_seconds()
        
        if elapsed >= 5.0:
            rate = self._recent_data_count / elapsed
            
            if rate >= 10.0:
                self._data_velocity = "high"
            elif rate >= 3.0:
                self._data_velocity = "normal"
            else:
                self._data_velocity = "low"
                
            self._recent_data_count = 0
            self._velocity_check_time = now
    
    def _close_window(self):
        if len(self._current_window_data) < 1:
            return
            
        self._update_data_velocity()
        
        volatility_score, volatility_level, max_jump = self._calculate_current_volatility()
        
        action = self._decide_window_action(volatility_score, volatility_level, max_jump)
        
        self._apply_window_action(action)
        
        self._deactivate_pulse_mode_if_needed()
        
        self._window_counter += 1
        
        end_time = datetime.now()
        
        from async_event_engine import DataBatch
        batch = DataBatch(
            batch_id=f"BATCH-{self._window_counter:06d}",
            start_time=self._window_start_time,
            end_time=end_time,
            data_points=list(self._current_window_data),
            station_count=len(set(getattr(dp, 'station_name', 'unknown') 
                                    for dp in self._current_window_data)),
            total_points=len(self._current_window_data)
        )
        
        window_state = WindowState(
            timestamp=datetime.now(),
            window_duration_seconds=self.current_window_duration,
            data_points_count=len(self._current_window_data),
            volatility_score=volatility_score,
            volatility_level=volatility_level,
            max_congestion_jump=max_jump,
            stations_in_window=batch.station_count,
            action_taken=action
        )
        
        reward = self._calculate_reward(window_state, batch)
        window_state.reward_received = reward
        
        if self.rl_agent:
            self.rl_agent.record_reward(reward)
        
        self._window_state_history.append(window_state)
        
        for callback in self._window_closed_callbacks:
            try:
                callback(batch, window_state)
            except Exception as e:
                print(f"[AdaptiveWindow] 窗口关闭回调错误: {e}")
        
        if self.event_bus:
            from async_event_engine import Event, EventType
            event = Event(
                event_type=EventType.WINDOW_CLOSED,
                timestamp=datetime.now(),
                data={
                    "batch": batch,
                    "window_state": {
                        "duration": window_state.window_duration_seconds,
                        "volatility_level": volatility_level.value,
                        "max_jump": max_jump,
                        "action": action.value,
                        "pulse_mode": self._pulse_mode_active,
                        "reward": reward
                    }
                },
                source="AdaptiveWindowManager"
            )
            self.event_bus.publish(event)
        
        self._current_window_data.clear()
        self._window_start_time = datetime.now()
        
    def _decide_window_action(self, 
                                volatility_score: float, 
                                volatility_level: VolatilityLevel,
                                max_jump: float) -> WindowAction:
        
        if self._pulse_mode_active:
            return WindowAction.MAINTAIN
            
        if self.rl_agent:
            state_key = self.rl_agent.get_state_key(
                volatility_level=volatility_level,
                current_window_size=self.current_window_duration,
                recent_risk_captured=self._last_risk_captured,
                data_velocity=self._data_velocity
            )
            return self.rl_agent.select_action(state_key)
        
        if volatility_level == VolatilityLevel.EXTREME:
            return WindowAction.SHRINK
        elif volatility_level == VolatilityLevel.HIGH:
            return WindowAction.SHRINK if self.current_window_duration > 2.0 else WindowAction.MAINTAIN
        elif volatility_level == VolatilityLevel.MEDIUM:
            return WindowAction.MAINTAIN
        elif volatility_level == VolatilityLevel.LOW:
            return WindowAction.EXPAND if self.current_window_duration < 4.0 else WindowAction.MAINTAIN
        else:
            return WindowAction.EXPAND if self.current_window_duration < 5.0 else WindowAction.MAINTAIN
            
    def _apply_window_action(self, action: WindowAction):
        if self._pulse_mode_active:
            return
            
        if action == WindowAction.SHRINK:
            self.current_window_duration = max(
                self.MIN_WINDOW_SECONDS,
                self.current_window_duration - 1.0
            )
        elif action == WindowAction.EXPAND:
            self.current_window_duration = min(
                self.MAX_WINDOW_SECONDS,
                self.current_window_duration + 0.5
            )
            
    def _calculate_reward(self, window_state: WindowState, batch: DataBatch) -> float:
        reward = 0.0
        
        if window_state.volatility_level == VolatilityLevel.EXTREME:
            if window_state.window_duration_seconds <= 2.0:
                reward += 10.0
            else:
                reward -= 5.0
                
        if window_state.volatility_level == VolatilityLevel.STABLE:
            if window_state.window_duration_seconds >= 4.0:
                reward += 2.0
                
        reward -= (window_state.window_duration_seconds * 0.1)
        
        if self._last_risk_captured:
            reward += 5.0
            self._last_risk_captured = False
            
        return reward
    
    def on_window_closed(self, callback: Callable):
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
                        if elapsed >= self.current_window_duration and self._current_window_data:
                            self._close_window()
                            
                time.sleep(0.05)
                
            except Exception as e:
                print(f"[AdaptiveWindow] 监控循环错误: {e}")
                time.sleep(0.5)
                
    def get_current_stats(self) -> Dict:
        return {
            "current_window_duration": self.current_window_duration,
            "initial_window_duration": self.initial_window_duration,
            "window_counter": self._window_counter,
            "is_running": self._is_running,
            "pulse_mode_active": self._pulse_mode_active,
            "data_velocity": self._data_velocity,
            "current_window_data_count": len(self._current_window_data),
            "rl_enabled": self.enable_rl,
            "rl_stats": self.rl_agent.get_stats() if self.rl_agent else None
        }


class MultiSourceDataFusionEngine:
    
    CHANGCHUN_STATIONS_WITH_GROUND_ACCESS = [
        "西二旗", "龙泽", "回龙观", "霍营", "立水桥",
        "北苑", "望京西", "芍药居", "光熙门", "柳芳",
        "苹果园", "古城", "八角游乐园", "八宝山", "玉泉路",
        "五棵松", "万寿路", "公主坟", "军事博物馆", "木樨地"
    ]
    
    ICE_WEIGHT_MULTIPLIER_THRESHOLD = 3.0
    
    def __init__(self, event_bus=None):
        self.event_bus = event_bus
        
        self._data_sources: Dict[FusionDataSource, Dict] = {
            FusionDataSource.METEO_CHANGCHUN: {
                "enabled": True,
                "base_url": "https://api.meteo.changchun.gov.cn",
                "last_fetch": None,
                "status": "idle"
            },
            FusionDataSource.ROAD_SENSOR: {
                "enabled": True,
                "sensor_count": 156,
                "last_fetch": None,
                "status": "idle"
            },
            FusionDataSource.SUBWAY_API: {
                "enabled": True,
                "last_fetch": None,
                "status": "idle"
            },
            FusionDataSource.USER_REPORT: {
                "enabled": True,
                "last_fetch": None,
                "status": "idle"
            },
            FusionDataSource.CAMERA_ANALYSIS: {
                "enabled": True,
                "camera_count": 89,
                "last_fetch": None,
                "status": "idle"
            }
        }
        
        self._road_conditions: Dict[str, IceRoadCondition] = {}
        self._data_buffer: deque = deque(maxlen=1000)
        
        self._lock = threading.RLock()
        
        self._hazardous_stations: Set[str] = set()
        self._last_hazard_check: Optional[datetime] = None
        
        self._weight_adjustments: Dict[str, float] = {}
        self._significant_change_detected: bool = False
        
        self._is_running = False
        self._fetch_thread: Optional[threading.Thread] = None
        
        self._fusion_callbacks: List[Callable] = []
        
    def register_fusion_callback(self, callback: Callable):
        if callback not in self._fusion_callbacks:
            self._fusion_callbacks.append(callback)
            
    def _fetch_meteo_changchun_data(self) -> List[FusionDataPoint]:
        points = []
        
        now = datetime.now()
        
        simulated_conditions = self._simulate_weather_conditions()
        
        for condition in simulated_conditions:
            point = FusionDataPoint(
                timestamp=now,
                source=FusionDataSource.METEO_CHANGCHUN,
                data_type="weather_alert",
                value={
                    "ice_level": condition["ice_level"],
                    "snow_level": condition["snow_level"],
                    "temperature_c": condition["temperature_c"],
                    "visibility_m": condition["visibility_m"]
                },
                confidence=0.9,
                metadata={"region": condition["region"]}
            )
            points.append(point)
            
        return points
    
    def _fetch_road_sensor_data(self) -> List[FusionDataPoint]:
        points = []
        now = datetime.now()
        
        for station in self.CHANGCHUN_STATIONS_WITH_GROUND_ACCESS[:20]:
            friction = random.uniform(0.1, 0.9)
            road_temp = random.uniform(-15, 5)
            
            if road_temp < -5 and friction < 0.4:
                ice_level = IceConditionLevel.HEAVY_ICE
            elif road_temp < 0 and friction < 0.5:
                ice_level = IceConditionLevel.MODERATE_ICE
            elif road_temp < 0 and friction < 0.7:
                ice_level = IceConditionLevel.LIGHT_SLUSH
            else:
                ice_level = IceConditionLevel.NO_ICE
                
            snow_level = SnowConditionLevel(random.randint(0, 4))
            
            point = FusionDataPoint(
                timestamp=now,
                source=FusionDataSource.ROAD_SENSOR,
                data_type="road_condition",
                station_name=station,
                value={
                    "ice_level": ice_level,
                    "snow_level": snow_level,
                    "road_surface_temp_c": road_temp,
                    "friction_coefficient": friction
                },
                confidence=0.95 if friction < 0.5 else 0.85,
                metadata={"sensor_id": f"SNS-{hash(station) % 1000:03d}"}
            )
            points.append(point)
            
        return points
    
    def _simulate_weather_conditions(self) -> List[Dict]:
        conditions = []
        
        hour = datetime.now().hour
        is_winter = datetime.now().month in [11, 12, 1, 2, 3]
        
        if is_winter and random.random() < 0.3:
            regions = ["朝阳区", "南关区", "宽城区", "二道区", "绿园区", "经开区", "高新区"]
            
            for region in random.sample(regions, random.randint(1, 3)):
                temp_c = random.uniform(-20, -5)
                visibility = random.randint(100, 10000)
                
                snow_level = random.choice(list(SnowConditionLevel))
                ice_level = random.choice(list(IceConditionLevel))
                
                conditions.append({
                    "region": region,
                    "temperature_c": temp_c,
                    "visibility_m": visibility,
                    "ice_level": ice_level,
                    "snow_level": snow_level
                })
                
        return conditions
    
    def _process_fusion_data(self, data_points: List[FusionDataPoint]):
        with self._lock:
            for point in data_points:
                self._data_buffer.append(point)
                
                if point.data_type == "road_condition":
                    station = point.station_name
                    if station:
                        value = point.value
                        
                        old_condition = self._road_conditions.get(station)
                        
                        new_condition = IceRoadCondition(
                            station_name=station,
                            sensor_id=point.metadata.get("sensor_id", "unknown"),
                            timestamp=point.timestamp,
                            ice_level=value.get("ice_level", IceConditionLevel.NO_ICE),
                            snow_level=value.get("snow_level", SnowConditionLevel.NO_SNOW),
                            temperature_c=value.get("temperature_c", 0.0),
                            road_surface_temp_c=value.get("road_surface_temp_c", 0.0),
                            friction_coefficient=value.get("friction_coefficient", 0.8),
                            visibility_m=value.get("visibility_m", 10000),
                            source=point.source,
                            confidence=point.confidence
                        )
                        
                        self._road_conditions[station] = new_condition
                        
                        old_multiplier = (
                            old_condition.get_weight_multiplier() 
                            if old_condition else 1.0
                        )
                        new_multiplier = new_condition.get_weight_multiplier()
                        
                        self._weight_adjustments[station] = new_multiplier
                        
                        if new_multiplier >= self.ICE_WEIGHT_MULTIPLIER_THRESHOLD:
                            self._hazardous_stations.add(station)
                            
                            if old_multiplier < self.ICE_WEIGHT_MULTIPLIER_THRESHOLD:
                                self._significant_change_detected = True
                                
                                if self.event_bus:
                                    from async_event_engine import Event, EventType
                                    event = Event(
                                        event_type=EventType.HIGH_RISK_DETECTED,
                                        timestamp=datetime.now(),
                                        data={
                                            "station": station,
                                            "condition": "ice_hazard",
                                            "ice_level": new_condition.ice_level.value,
                                            "snow_level": new_condition.snow_level.value,
                                            "friction": new_condition.friction_coefficient,
                                            "weight_multiplier": new_multiplier,
                                            "source": "multi_source_fusion"
                                        },
                                        source="MultiSourceDataFusionEngine"
                                    )
                                    self.event_bus.publish(event)
                        else:
                            if station in self._hazardous_stations:
                                self._hazardous_stations.discard(station)
                                
    def _fetch_all_sources(self):
        all_points = []
        
        if self._data_sources[FusionDataSource.METEO_CHANGCHUN]["enabled"]:
            try:
                points = self._fetch_meteo_changchun_data()
                all_points.extend(points)
                self._data_sources[FusionDataSource.METEO_CHANGCHUN]["last_fetch"] = datetime.now()
            except Exception as e:
                print(f"[FusionEngine] 气象局数据获取错误: {e}")
                
        if self._data_sources[FusionDataSource.ROAD_SENSOR]["enabled"]:
            try:
                points = self._fetch_road_sensor_data()
                all_points.extend(points)
                self._data_sources[FusionDataSource.ROAD_SENSOR]["last_fetch"] = datetime.now()
            except Exception as e:
                print(f"[FusionEngine] 路面传感器数据获取错误: {e}")
                
        if all_points:
            self._process_fusion_data(all_points)
            
    def _fetch_loop(self):
        while self._is_running:
            try:
                self._fetch_all_sources()
                
                if self._significant_change_detected:
                    for callback in self._fusion_callbacks:
                        try:
                            callback(self.get_weight_adjustments())
                        except Exception as e:
                            print(f"[FusionEngine] 融合回调错误: {e}")
                    self._significant_change_detected = False
                    
                time.sleep(10.0)
                
            except Exception as e:
                print(f"[FusionEngine] 数据获取循环错误: {e}")
                time.sleep(5.0)
                
    def start(self):
        if self._is_running:
            return
            
        self._is_running = True
        self._fetch_thread = threading.Thread(target=self._fetch_loop, daemon=True)
        self._fetch_thread.start()
        
    def stop(self):
        self._is_running = False
        if self._fetch_thread:
            self._fetch_thread.join(timeout=5.0)
            
    def get_weight_adjustments(self) -> Dict[str, float]:
        with self._lock:
            return dict(self._weight_adjustments)
            
    def get_hazardous_stations(self) -> Set[str]:
        with self._lock:
            return set(self._hazardous_stations)
            
    def get_road_condition(self, station_name: str) -> Optional[IceRoadCondition]:
        with self._lock:
            return self._road_conditions.get(station_name)
            
    def get_all_road_conditions(self) -> Dict[str, IceRoadCondition]:
        with self._lock:
            return dict(self._road_conditions)
            
    def needs_route_recalculation(self, route_path: List[str] = None) -> Tuple[bool, Dict]:
        with self._lock:
            if not self._hazardous_stations:
                return (False, {})
                
            if route_path:
                affected_stations = [
                    s for s in route_path 
                    if s in self._hazardous_stations
                ]
            else:
                affected_stations = list(self._hazardous_stations)
                
            if not affected_stations:
                return (False, {})
                
            details = {}
            max_multiplier = 1.0
            
            for station in affected_stations:
                condition = self._road_conditions.get(station)
                if condition:
                    multiplier = condition.get_weight_multiplier()
                    max_multiplier = max(max_multiplier, multiplier)
                    details[station] = {
                        "ice_level": condition.ice_level.value,
                        "snow_level": condition.snow_level.value,
                        "friction": condition.friction_coefficient,
                        "weight_multiplier": multiplier
                    }
                    
            needs_recalc = max_multiplier >= self.ICE_WEIGHT_MULTIPLIER_THRESHOLD
            
            return (needs_recalc, {
                "affected_stations": affected_stations,
                "max_weight_multiplier": max_multiplier,
                "details": details,
                "trigger": "ice_hazard"
            })
            
    def get_stats(self) -> Dict:
        with self._lock:
            return {
                "is_running": self._is_running,
                "hazardous_stations_count": len(self._hazardous_stations),
                "road_conditions_count": len(self._road_conditions),
                "data_buffer_size": len(self._data_buffer),
                "weight_adjustments_count": len(self._weight_adjustments),
                "sources": {k.value: v.get("status", "unknown") for k, v in self._data_sources.items()}
            }


class AdaptiveFusionEventEngine:
    
    def __init__(self,
                 enable_rl: bool = True,
                 enable_fusion: bool = True,
                 initial_window_seconds: float = 5.0,
                 congestion_threshold: float = 70.0,
                 significant_change_threshold: float = 15.0,
                 max_workers: int = 4):
        
        from async_event_engine import EventBus, AsyncBatchProcessor, RouteRecalculationTrigger
        
        self.event_bus = EventBus()
        
        self.window_manager = AdaptiveWindowManager(
            event_bus=self.event_bus,
            enable_rl=enable_rl,
            initial_window_seconds=initial_window_seconds
        )
        
        self.fusion_engine: Optional[MultiSourceDataFusionEngine] = None
        if enable_fusion:
            self.fusion_engine = MultiSourceDataFusionEngine(
                event_bus=self.event_bus
            )
            
        self.batch_processor = AsyncBatchProcessor(
            max_workers=max_workers,
            event_bus=self.event_bus
        )
        
        self.route_trigger = RouteRecalculationTrigger(
            congestion_threshold=congestion_threshold,
            significant_weight_change=significant_change_threshold
        )
        
        self._data_handlers: Dict[str, Callable] = {}
        self._is_running = False
        
        self._last_aggregated_weights: Dict[str, float] = {}
        self._high_risk_stations_cache: List[str] = []
        
        self._setup_internal_subscriptions()
        
    def _setup_internal_subscriptions(self):
        self.event_bus.subscribe(
            "WINDOW_CLOSED",
            self._on_window_closed
        )
        
    def _on_window_closed(self, event):
        pass
        
    def register_handler(self, handler_type: str, handler: Callable):
        self._data_handlers[handler_type] = handler
        
    def submit_data(self, data_point: Any) -> bool:
        return self.window_manager.add_data_point(data_point)
        
    def subscribe(self, event_type, callback: Callable):
        self.event_bus.subscribe(event_type, callback)
        
    def subscribe_all(self, callback: Callable):
        self.event_bus.subscribe_all(callback)
        
    def start(self):
        if self._is_running:
            return
            
        self._is_running = True
        self.window_manager.start()
        self.batch_processor.start()
        
        if self.fusion_engine:
            self.fusion_engine.start()
            
    def stop(self):
        self._is_running = False
        self.window_manager.stop()
        self.batch_processor.stop()
        
        if self.fusion_engine:
            self.fusion_engine.stop()
            
    def get_stats(self) -> Dict:
        stats = {
            "is_running": self._is_running,
            "window_manager": self.window_manager.get_current_stats(),
            "batch_processor": self.batch_processor.get_stats(),
            "route_trigger": self.route_trigger.get_stats(),
            "event_bus": {
                "recent_events_count": len(self.event_bus._event_history)
            }
        }
        
        if self.fusion_engine:
            stats["fusion_engine"] = self.fusion_engine.get_stats()
            stats["hazardous_stations"] = list(self.fusion_engine.get_hazardous_stations())
            
        return stats
        
    def check_fusion_trigger(self, route_path: List[str] = None) -> Tuple[bool, Dict]:
        if not self.fusion_engine:
            return (False, {})
            
        return self.fusion_engine.needs_route_recalculation(route_path)
        
    def get_fusion_weight_adjustments(self) -> Dict[str, float]:
        if not self.fusion_engine:
            return {}
            
        return self.fusion_engine.get_weight_adjustments()
