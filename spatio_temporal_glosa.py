#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
时空窗协同与 GLOSA 绿波车速引导模块
====================================
长春"双智"试点城市专属车路协同控制

核心特性：
1. 绿灯通过概率计算引擎
2. 时空窗协同路径规划
3. GLOSA 绿波车速引导策略
4. 车路协同控制闭环

作者：城市脉搏团队 - 车路协同版
"""

import threading
import time
import math
from datetime import datetime, timedelta
from dataclasses import dataclass, field
from enum import Enum
from typing import Dict, List, Optional, Callable, Any, Tuple
from collections import defaultdict, deque


class SignalPhaseTiming(Enum):
    GREEN_START = "green_start"
    GREEN = "green"
    YELLOW_START = "yellow_start"
    YELLOW = "yellow"
    RED_START = "red_start"
    RED = "red"


class GLOSAAction(Enum):
    ACCELERATE = "accelerate"
    MAINTAIN = "maintain"
    DECELERATE = "decelerate"
    CRUISE_TO_GREEN = "cruise_to_green"
    COAST_TO_RED = "coast_to_red"


@dataclass
class SignalPhaseState:
    intersection_id: str
    approach_id: int
    current_phase: str
    time_remaining_seconds: float
    green_start_seconds: float = 0.0
    green_duration_seconds: float = 25.0
    yellow_duration_seconds: float = 3.0
    red_duration_seconds: float = 32.0
    confidence: float = 1.0
    timestamp: datetime = field(default_factory=datetime.now)
    
    @property
    def cycle_duration(self) -> float:
        return self.green_duration_seconds + self.yellow_duration_seconds + self.red_duration_seconds
    
    def get_phase_at_time(self, seconds_from_now: float) -> Tuple[str, float]:
        total_time = seconds_from_now
        
        phase_order = [
            ("green", self.green_duration_seconds),
            ("yellow", self.yellow_duration_seconds),
            ("red", self.red_duration_seconds)
        ]
        
        phase_map = {
            "green": 0,
            "yellow": 1,
            "red": 2
        }
        
        current_idx = phase_map.get(self.current_phase, 0)
        
        remaining_in_current = self.time_remaining_seconds
        
        if total_time < remaining_in_current:
            return (self.current_phase, remaining_in_current - total_time)
        
        total_time -= remaining_in_current
        
        cycles = int(total_time // self.cycle_duration)
        remaining = total_time % self.cycle_duration
        
        idx = current_idx
        accumulated = 0.0
        
        for i in range(len(phase_order)):
            next_idx = (current_idx + 1 + i) % len(phase_order)
            phase_name, duration = phase_order[next_idx]
            
            if accumulated + duration > remaining:
                return (phase_name, accumulated + duration - remaining)
            
            accumulated += duration
            
        return (phase_order[current_idx][0], self.time_remaining_seconds)
    
    def get_next_green_window(self, seconds_from_now: float = 0.0) -> Optional[Tuple[float, float]]:
        target_time = seconds_from_now
        
        phase, remaining = self.get_phase_at_time(target_time)
        
        if phase == "green":
            return (target_time, target_time + remaining)
        elif phase == "yellow":
            red_start = target_time + remaining
            return (red_start + self.red_duration_seconds, 
                    red_start + self.red_duration_seconds + self.green_duration_seconds)
        else:
            return (target_time + remaining,
                    target_time + remaining + self.green_duration_seconds)
        
        return None


@dataclass
class GreenLightProbability:
    intersection_id: str
    vehicle_id: str
    arrival_seconds: float
    arrival_phase: str
    arrival_phase_remaining: float
    green_probability: float
    recommended_action: GLOSAAction
    recommended_speed_mps: float
    reason: str
    details: Dict[str, Any] = field(default_factory=dict)
    
    def to_dict(self) -> Dict:
        return {
            "intersection_id": self.intersection_id,
            "vehicle_id": self.vehicle_id,
            "arrival_seconds": round(self.arrival_seconds, 2),
            "arrival_phase": self.arrival_phase,
            "phase_remaining_seconds": round(self.arrival_phase_remaining, 2),
            "green_probability": round(self.green_probability * 100, 1),
            "recommended_action": self.recommended_action.value,
            "recommended_speed_kmh": round(self.recommended_speed_mps * 3.6, 1),
            "reason": self.reason,
            "details": self.details
        }


@dataclass
class GLOSAAdvisory:
    vehicle_id: str
    timestamp: datetime
    current_speed_mps: float
    recommended_speed_mps: float
    recommended_action: GLOSAAction
    target_intersection: str
    distance_to_intersection_meters: float
    expected_arrival_seconds: float
    expected_arrival_phase: str
    green_window_start: Optional[float]
    green_window_end: Optional[float]
    acceleration_needed: float
    urgency_level: int
    message: str
    
    def to_dict(self) -> Dict:
        return {
            "vehicle_id": self.vehicle_id,
            "timestamp": self.timestamp.isoformat(),
            "current_speed_kmh": round(self.current_speed_mps * 3.6, 1),
            "recommended_speed_kmh": round(self.recommended_speed_mps * 3.6, 1),
            "recommended_action": self.recommended_action.value,
            "target_intersection": self.target_intersection,
            "distance_to_intersection_meters": round(self.distance_to_intersection_meters, 1),
            "expected_arrival_seconds": round(self.expected_arrival_seconds, 2),
            "expected_arrival_phase": self.expected_arrival_phase,
            "urgency_level": self.urgency_level,
            "message": self.message
        }


@dataclass
class SpatioTemporalPathLeg:
    from_location: str
    to_location: str
    distance_km: float
    expected_duration_seconds: float
    expected_start_time: datetime
    expected_end_time: datetime
    
    intersections: List[Dict[str, Any]] = field(default_factory=list)
    
    green_light_probability: float = 1.0
    total_wait_time_seconds: float = 0.0
    traffic_light_adjustment_factor: float = 1.0
    
    def to_dict(self) -> Dict:
        return {
            "from": self.from_location,
            "to": self.to_location,
            "distance_km": round(self.distance_km, 2),
            "expected_duration_seconds": round(self.expected_duration_seconds, 1),
            "expected_start": self.expected_start_time.isoformat(),
            "expected_end": self.expected_end_time.isoformat(),
            "intersections_count": len(self.intersections),
            "intersections": self.intersections,
            "green_light_probability_pct": round(self.green_light_probability * 100, 1),
            "expected_wait_time_seconds": round(self.total_wait_time_seconds, 1),
            "adjustment_factor": round(self.traffic_light_adjustment_factor, 2)
        }


@dataclass
class SpatioTemporalPathResult:
    request_id: str
    legs: List[SpatioTemporalPathLeg]
    
    total_distance_km: float
    total_duration_seconds: float
    total_expected_wait_seconds: float
    overall_green_probability: float
    
    recommended: bool = False
    timestamp: datetime = field(default_factory=datetime.now)
    
    def to_dict(self) -> Dict:
        return {
            "request_id": self.request_id,
            "legs_count": len(self.legs),
            "legs": [leg.to_dict() for leg in self.legs],
            "summary": {
                "total_distance_km": round(self.total_distance_km, 2),
                "total_duration_seconds": round(self.total_duration_seconds, 1),
                "total_wait_time_seconds": round(self.total_expected_wait_seconds, 1),
                "overall_green_probability_pct": round(self.overall_green_probability * 100, 1)
            },
            "recommended": self.recommended,
            "timestamp": self.timestamp.isoformat()
        }


class SignalPhaseTimingManager:
    
    def __init__(self, v2x_manager=None):
        self.v2x_manager = v2x_manager
        
        self._signal_states: Dict[str, SignalPhaseState] = {}
        self._intersection_configs: Dict[str, Dict] = {}
        
        self._lock = threading.RLock()
        
        self._init_changchun_intersections()
        
    def _init_changchun_intersections(self):
        self._intersection_configs = {
            "CC_INT_001": {
                "name": "人民广场",
                "approaches": 4,
                "green_duration": 35.0,
                "yellow_duration": 3.0,
                "red_duration": 45.0
            },
            "CC_INT_002": {
                "name": "解放大路与同志街",
                "approaches": 4,
                "green_duration": 30.0,
                "yellow_duration": 3.0,
                "red_duration": 40.0
            },
            "CC_INT_003": {
                "name": "自由大路与人民大街",
                "approaches": 4,
                "green_duration": 40.0,
                "yellow_duration": 3.0,
                "red_duration": 50.0
            },
            "CC_INT_004": {
                "name": "卫星路与前进大街",
                "approaches": 4,
                "green_duration": 45.0,
                "yellow_duration": 3.0,
                "red_duration": 40.0
            },
            "CC_INT_005": {
                "name": "东风大街与奔驰路",
                "approaches": 4,
                "green_duration": 25.0,
                "yellow_duration": 3.0,
                "red_duration": 32.0
            }
        }
        
        for int_id, config in self._intersection_configs.items():
            self._signal_states[int_id] = SignalPhaseState(
                intersection_id=int_id,
                approach_id=1,
                current_phase="green",
                time_remaining_seconds=config["green_duration"],
                green_duration_seconds=config["green_duration"],
                yellow_duration_seconds=config["yellow_duration"],
                red_duration_seconds=config["red_duration"],
                confidence=0.95
            )
    
    def update_from_spat(self, spat_message) -> bool:
        int_id = spat_message.intersection_id
        
        with self._lock:
            if int_id not in self._intersection_configs:
                return False
                
            config = self._intersection_configs[int_id]
            
            phase_map = {
                "green": "green",
                "yellow": "yellow",
                "red": "red",
                "flashing_yellow": "yellow"
            }
            
            self._signal_states[int_id] = SignalPhaseState(
                intersection_id=int_id,
                approach_id=spat_message.approach_id,
                current_phase=phase_map.get(spat_message.phase.value, "red"),
                time_remaining_seconds=spat_message.time_remaining_seconds,
                green_duration_seconds=config["green_duration"],
                yellow_duration_seconds=config["yellow_duration"],
                red_duration_seconds=config["red_duration"],
                confidence=spat_message.confidence,
                timestamp=datetime.now()
            )
            
            return True
    
    def get_signal_state(self, intersection_id: str) -> Optional[SignalPhaseState]:
        with self._lock:
            return self._signal_states.get(intersection_id)
    
    def get_all_intersections(self) -> List[str]:
        with self._lock:
            return list(self._signal_states.keys())


class GreenLightProbabilityEngine:
    
    def __init__(self, signal_manager: SignalPhaseTimingManager):
        self.signal_manager = signal_manager
        
        self._speed_limit_mps = 13.89
        self._min_speed_mps = 5.56
        self._max_acceleration_mps2 = 2.0
        self._max_deceleration_mps2 = 2.5
        
        self._yellow_ignore_threshold_seconds = 2.0
        
    def calculate_green_probability(self,
                                    intersection_id: str,
                                    distance_meters: float,
                                    current_speed_mps: float,
                                    vehicle_id: str = "unknown") -> GreenLightProbability:
        
        signal_state = self.signal_manager.get_signal_state(intersection_id)
        
        if not signal_state:
            return GreenLightProbability(
                intersection_id=intersection_id,
                vehicle_id=vehicle_id,
                arrival_seconds=0.0,
                arrival_phase="unknown",
                arrival_phase_remaining=0.0,
                green_probability=0.5,
                recommended_action=GLOSAAction.MAINTAIN,
                recommended_speed_mps=current_speed_mps,
                reason="无信号灯数据，使用默认概率",
                details={"status": "no_signal_data"}
            )
        
        if current_speed_mps <= 0:
            current_speed_mps = self._speed_limit_mps * 0.7
            
        expected_arrival_seconds = distance_meters / current_speed_mps
        
        arrival_phase, phase_remaining = signal_state.get_phase_at_time(expected_arrival_seconds)
        
        probability = 0.0
        action = GLOSAAction.MAINTAIN
        recommended_speed = current_speed_mps
        reason = ""
        
        if arrival_phase == "green":
            if phase_remaining > 3.0:
                probability = 0.95
                action = GLOSAAction.MAINTAIN
                recommended_speed = current_speed_mps
                reason = f"预计绿灯到达，剩余 {phase_remaining:.1f} 秒"
            else:
                probability = 0.7
                action = GLOSAAction.MAINTAIN
                reason = f"绿灯即将结束，剩余 {phase_remaining:.1f} 秒，注意黄灯"
                
        elif arrival_phase == "yellow":
            if phase_remaining < self._yellow_ignore_threshold_seconds:
                probability = 0.3
                action = GLOSAAction.DECELERATE
                recommended_speed = min(current_speed_mps * 0.7, self._min_speed_mps)
                reason = f"预计黄灯到达，建议减速停车"
            else:
                probability = 0.5
                action = GLOSAAction.MAINTAIN
                reason = "黄灯期间，需谨慎判断"
                
        else:
            green_window = signal_state.get_next_green_window(expected_arrival_seconds)
            
            if green_window:
                green_start, green_end = green_window
                wait_seconds = green_start - expected_arrival_seconds
                
                if wait_seconds > 0:
                    if wait_seconds <= 10.0:
                        probability = 0.8
                        
                        extra_time_needed = wait_seconds
                        current_arrival = expected_arrival_seconds
                        
                        target_arrival = green_start + (green_end - green_start) * 0.3
                        
                        if target_arrival > current_arrival:
                            required_speed = distance_meters / target_arrival
                            
                            if required_speed >= self._min_speed_mps:
                                recommended_speed = max(required_speed, self._min_speed_mps)
                                action = GLOSAAction.CRUISE_TO_GREEN
                                reason = f"预计红灯到达，建议减速到 {recommended_speed*3.6:.0f} km/h，绿灯时到达"
                            else:
                                probability = 0.6
                                action = GLOSAAction.COAST_TO_RED
                                recommended_speed = self._min_speed_mps * 0.5
                                reason = f"等待时间过长 ({wait_seconds:.1f}秒)，建议滑行停车等待"
                        else:
                            probability = 0.7
                            action = GLOSAAction.MAINTAIN
                            reason = "预计红灯结束前到达"
                    else:
                        probability = 0.4
                        action = GLOSAAction.COAST_TO_RED
                        recommended_speed = self._min_speed_mps * 0.3
                        reason = f"等待时间过长 ({wait_seconds:.1f}秒)，建议停车等待"
                else:
                    probability = 0.7
                    action = GLOSAAction.MAINTAIN
                    reason = "预计绿灯到达"
            else:
                probability = 0.3
                action = GLOSAAction.COAST_TO_RED
                reason = "无法获取绿灯窗口信息"
        
        recommended_speed = max(min(recommended_speed, self._speed_limit_mps), self._min_speed_mps * 0.3)
        
        details = {
            "distance_meters": distance_meters,
            "current_speed_kmh": current_speed_mps * 3.6,
            "expected_arrival_seconds": expected_arrival_seconds,
            "signal_state": {
                "current_phase": signal_state.current_phase,
                "time_remaining": signal_state.time_remaining_seconds,
                "cycle_duration": signal_state.cycle_duration
            }
        }
        
        return GreenLightProbability(
            intersection_id=intersection_id,
            vehicle_id=vehicle_id,
            arrival_seconds=expected_arrival_seconds,
            arrival_phase=arrival_phase,
            arrival_phase_remaining=phase_remaining,
            green_probability=probability,
            recommended_action=action,
            recommended_speed_mps=recommended_speed,
            reason=reason,
            details=details
        )
    
    def calculate_optimal_speed_for_green(self,
                                            intersection_id: str,
                                            distance_meters: float,
                                            current_speed_mps: float) -> Optional[GLOSAAdvisory]:
        
        signal_state = self.signal_manager.get_signal_state(intersection_id)
        
        if not signal_state:
            return None
            
        green_window = signal_state.get_next_green_window(0)
        
        if not green_window:
            return None
            
        green_start, green_end = green_window
        green_duration = green_end - green_start
        
        current_arrival = distance_meters / max(current_speed_mps, 0.1)
        
        target_arrival = green_start + green_duration * 0.3
        
        urgency = 0
        action = GLOSAAction.MAINTAIN
        recommended_speed = current_speed_mps
        message = ""
        
        if current_arrival < green_start:
            wait_needed = green_start - current_arrival
            
            if wait_needed <= 5.0:
                urgency = 1
                action = GLOSAAction.CRUISE_TO_GREEN
                target_arrival = green_start + green_duration * 0.2
                recommended_speed = distance_meters / target_arrival
                message = f"提前到达，建议减速到 {recommended_speed*3.6:.0f} km/h，等待绿灯"
            elif wait_needed <= 15.0:
                urgency = 2
                action = GLOSAAction.CRUISE_TO_GREEN
                target_arrival = green_start + green_duration * 0.1
                recommended_speed = distance_meters / target_arrival
                message = f"需要等待 {wait_needed:.1f} 秒，建议调整车速"
            else:
                urgency = 3
                action = GLOSAAction.COAST_TO_RED
                recommended_speed = min(current_speed_mps * 0.5, 8.0)
                message = f"等待时间过长 ({wait_needed:.1f}秒)，建议停车等待"
                
        elif current_arrival > green_end:
            missed_by = current_arrival - green_end
            
            if missed_by <= 3.0:
                urgency = 2
                action = GLOSAAction.ACCELERATE
                recommended_speed = min(current_speed_mps * 1.2, self._speed_limit_mps)
                message = f"可能错过绿灯，建议加速到 {recommended_speed*3.6:.0f} km/h"
            else:
                urgency = 3
                action = GLOSAAction.COAST_TO_RED
                next_green_start = green_end + signal_state.yellow_duration_seconds + signal_state.red_duration_seconds
                recommended_speed = distance_meters / next_green_start
                message = f"已错过绿灯，建议减速等待下一轮"
        else:
            urgency = 0
            action = GLOSAAction.MAINTAIN
            recommended_speed = current_speed_mps
            message = "预计绿灯到达，保持当前车速"
        
        recommended_speed = max(min(recommended_speed, self._speed_limit_mps), self._min_speed_mps * 0.3)
        
        arrival_phase, phase_remaining = signal_state.get_phase_at_time(
            distance_meters / recommended_speed
        )
        
        return GLOSAAdvisory(
            vehicle_id="shuttle",
            timestamp=datetime.now(),
            current_speed_mps=current_speed_mps,
            recommended_speed_mps=recommended_speed,
            recommended_action=action,
            target_intersection=intersection_id,
            distance_to_intersection_meters=distance_meters,
            expected_arrival_seconds=distance_meters / recommended_speed,
            expected_arrival_phase=arrival_phase,
            green_window_start=green_start,
            green_window_end=green_end,
            acceleration_needed=(recommended_speed - current_speed_mps) / max(1.0, distance_meters / recommended_speed),
            urgency_level=urgency,
            message=message
        )


class GLOSAController:
    
    def __init__(self,
                 signal_manager: SignalPhaseTimingManager,
                 probability_engine: GreenLightProbabilityEngine,
                 shuttle_manager=None):
        
        self.signal_manager = signal_manager
        self.probability_engine = probability_engine
        self.shuttle_manager = shuttle_manager
        
        self._route_intersections: Dict[str, List[str]] = {}
        self._active_advisories: Dict[str, GLOSAAdvisory] = {}
        
        self._lock = threading.RLock()
        
        self._advisory_callbacks: List[Callable] = []
        
        self._is_running = False
        self._control_thread: Optional[threading.Thread] = None
        
    def register_route_intersections(self, route_id: str, intersections: List[str]):
        with self._lock:
            self._route_intersections[route_id] = intersections
            
    def register_advisory_callback(self, callback: Callable):
        with self._lock:
            if callback not in self._advisory_callbacks:
                self._advisory_callbacks.append(callback)
                
    def get_advisory_for_vehicle(self,
                                  vehicle_id: str,
                                  intersection_id: str,
                                  distance_meters: float,
                                  current_speed_mps: float) -> Optional[GLOSAAdvisory]:
        
        advisory = self.probability_engine.calculate_optimal_speed_for_green(
            intersection_id,
            distance_meters,
            current_speed_mps
        )
        
        if advisory:
            advisory.vehicle_id = vehicle_id
            
            with self._lock:
                self._active_advisories[vehicle_id] = advisory
                
            self._notify_callbacks(advisory)
            
        return advisory
    
    def _notify_callbacks(self, advisory: GLOSAAdvisory):
        with self._lock:
            callbacks = list(self._advisory_callbacks)
            
        for callback in callbacks:
            try:
                callback(advisory)
            except Exception as e:
                print(f"[GLOSAController] 回调错误: {e}")
                
    def start(self):
        if self._is_running:
            return
            
        self._is_running = True
        self._control_thread = threading.Thread(
            target=self._control_loop,
            daemon=True
        )
        self._control_thread.start()
        
    def stop(self):
        self._is_running = False
        if self._control_thread:
            self._control_thread.join(timeout=2.0)
            
    def _control_loop(self):
        while self._is_running:
            try:
                if self.shuttle_manager:
                    with self._lock:
                        shuttles = list(self.shuttle_manager._shuttles.values())
                        
                    for shuttle in shuttles:
                        if shuttle.status in ["en_route", "pickup", "dropoff"]:
                            intersections = self.signal_manager.get_all_intersections()
                            
                            for int_id in intersections:
                                signal_state = self.signal_manager.get_signal_state(int_id)
                                if signal_state and hasattr(signal_state, 'location'):
                                    distance = shuttle.location.distance_to(signal_state.location) * 1000
                                    
                                    if 50 <= distance <= 500:
                                        advisory = self.get_advisory_for_vehicle(
                                            shuttle.vehicle_id,
                                            int_id,
                                            distance,
                                            shuttle.speed_mps
                                        )
                                        
                time.sleep(0.5)
                
            except Exception as e:
                print(f"[GLOSAController] 控制循环错误: {e}")
                time.sleep(1.0)
                
    def get_active_advisories(self) -> List[GLOSAAdvisory]:
        with self._lock:
            return list(self._active_advisories.values())


class SpatioTemporalPathPlanner:
    
    def __init__(self,
                 signal_manager: SignalPhaseTimingManager,
                 probability_engine: GreenLightProbabilityEngine,
                 base_planner=None):
        
        self.signal_manager = signal_manager
        self.probability_engine = probability_engine
        self.base_planner = base_planner
        
        self._request_counter = 0
        
        self._avg_speed_mps = 8.33
        self._intersections_per_km = 0.8
        
    def plan_spatio_temporal_path(self,
                                   origin_location: str,
                                   destination_location: str,
                                   mode: str = "shuttle",
                                   start_time: datetime = None) -> Optional[SpatioTemporalPathResult]:
        
        start_time = start_time or datetime.now()
        
        base_result = None
        if self.base_planner:
            base_results = self.base_planner.plan_journey(
                origin_location,
                destination_location,
                False, False,
                "fastest"
            )
            if base_results:
                base_result = base_results[0]
                
        leg = self._create_spatio_temporal_leg(
            origin_location,
            destination_location,
            start_time,
            base_result
        )
        
        if not leg:
            return None
            
        self._request_counter += 1
        
        overall_probability = leg.green_light_probability
        total_wait = leg.total_wait_time_seconds
        
        return SpatioTemporalPathResult(
            request_id=f"ST_{self._request_counter:06d}",
            legs=[leg],
            total_distance_km=leg.distance_km,
            total_duration_seconds=leg.expected_duration_seconds,
            total_expected_wait_seconds=total_wait,
            overall_green_probability=overall_probability,
            recommended=True
        )
        
    def _create_spatio_temporal_leg(self,
                                      from_loc: str,
                                      to_loc: str,
                                      start_time: datetime,
                                      base_result: Any = None) -> Optional[SpatioTemporalPathLeg]:
        
        if base_result and base_result.legs:
            base_leg = base_result.legs[0]
            distance_km = base_leg.distance_km
            duration_seconds = base_leg.duration_minutes * 60
        else:
            distance_km = 5.0
            duration_seconds = 900
            
        intersection_count = max(1, int(distance_km * self._intersections_per_km))
        
        intersections = self.signal_manager.get_all_intersections()
        
        intersection_details = []
        total_green_prob = 1.0
        total_wait_time = 0.0
        
        for i in range(min(intersection_count, len(intersections))):
            int_id = intersections[i]
            
            distance_to_int = (distance_km * 1000) * (i + 1) / max(intersection_count, 1)
            
            prob_result = self.probability_engine.calculate_green_probability(
                int_id,
                distance_to_int,
                self._avg_speed_mps,
                "planning"
            )
            
            total_green_prob *= prob_result.green_probability
            
            if prob_result.arrival_phase == "red":
                wait_time = prob_result.arrival_phase_remaining
                total_wait_time += wait_time
            elif prob_result.arrival_phase == "yellow":
                wait_time = prob_result.arrival_phase_remaining + 10.0
                total_wait_time += wait_time
                
            intersection_details.append({
                "intersection_id": int_id,
                "distance_meters": round(distance_to_int, 1),
                "arrival_phase": prob_result.arrival_phase,
                "green_probability_pct": round(prob_result.green_probability * 100, 1),
                "recommended_action": prob_result.recommended_action.value,
                "recommended_speed_kmh": round(prob_result.recommended_speed_mps * 3.6, 1),
                "reason": prob_result.reason
            })
            
        adjustment_factor = 1.0 + (1.0 - total_green_probability) * 0.5
        
        adjusted_duration = duration_seconds * adjustment_factor
        
        return SpatioTemporalPathLeg(
            from_location=from_loc,
            to_location=to_loc,
            distance_km=distance_km,
            expected_duration_seconds=adjusted_duration,
            expected_start_time=start_time,
            expected_end_time=start_time + timedelta(seconds=adjusted_duration),
            intersections=intersection_details,
            green_light_probability=total_green_probability,
            total_wait_time_seconds=total_wait_time,
            traffic_light_adjustment_factor=adjustment_factor
        )
        
    def compare_paths_without_spatio_temporal(self,
                                                origin: str,
                                                destination: str) -> Dict[str, Any]:
        
        st_path = self.plan_spatio_temporal_path(origin, destination)
        
        if not st_path:
            return {"error": "无法规划时空路径"}
            
        base_distance = st_path.total_distance_km
        base_duration = base_distance * 1000 / self._avg_speed_mps
        
        return {
            "spatio_temporal_path": st_path.to_dict(),
            "comparison": {
                "base_duration_seconds": round(base_duration, 1),
                "adjusted_duration_seconds": round(st_path.total_duration_seconds, 1),
                "time_difference_seconds": round(st_path.total_duration_seconds - base_duration, 1),
                "time_difference_pct": round((st_path.total_duration_seconds - base_duration) / base_duration * 100, 1),
                "green_probability_pct": round(st_path.overall_green_probability * 100, 1),
                "expected_wait_time_seconds": round(st_path.total_expected_wait_seconds, 1)
            },
            "insights": self._generate_insights(st_path)
        }
        
    def _generate_insights(self, st_path: SpatioTemporalPathResult) -> List[str]:
        insights = []
        
        prob = st_path.overall_green_probability
        
        if prob >= 0.8:
            insights.append(f"绿灯通过率较高 ({prob*100:.0f}%)，路线选择良好")
        elif prob >= 0.5:
            insights.append(f"绿灯通过率中等 ({prob*100:.0f}%)，预计有少量等待")
        else:
            insights.append(f"绿灯通过率较低 ({prob*100:.0f}%)，建议考虑备选路线")
            
        if st_path.total_expected_wait_seconds > 30:
            insights.append(f"预计等待时间较长 ({st_path.total_expected_wait_seconds:.0f}秒)")
        elif st_path.total_expected_wait_seconds > 10:
            insights.append(f"预计等待时间适中 ({st_path.total_expected_wait_seconds:.0f}秒)")
        else:
            insights.append(f"预计等待时间较短 ({st_path.total_expected_wait_seconds:.0f}秒)")
            
        for leg in st_path.legs:
            for intersection in leg.intersections:
                if intersection["recommended_action"] in ["accelerate", "decelerate"]:
                    insights.append(
                        f"在 {intersection['intersection_id']} 建议 {intersection['recommended_action']}"
                    )
                    break
                    
        return insights


class ChangchunV2XCoordinator:
    
    def __init__(self,
                 v2x_manager=None,
                 shuttle_manager=None,
                 base_planner=None):
        
        self.v2x_manager = v2x_manager
        self.shuttle_manager = shuttle_manager
        
        self.signal_manager = SignalPhaseTimingManager(v2x_manager)
        self.probability_engine = GreenLightProbabilityEngine(self.signal_manager)
        
        self.glosa_controller = GLOSAController(
            self.signal_manager,
            self.probability_engine,
            shuttle_manager
        )
        
        self.st_planner = SpatioTemporalPathPlanner(
            self.signal_manager,
            self.probability_engine,
            base_planner
        )
        
        self._is_running = False
        
        self._status_callbacks: List[Callable] = []
        
    def register_status_callback(self, callback: Callable):
        if callback not in self._status_callbacks:
            self._status_callbacks.append(callback)
            
    def _notify_status(self, message: str, data: Dict = None):
        for callback in self._status_callbacks:
            try:
                callback(message, data or {})
            except Exception as e:
                print(f"[V2XCoordinator] 状态回调错误: {e}")
                
    def start(self):
        if self._is_running:
            return
            
        self._is_running = True
        
        if self.v2x_manager:
            self.v2x_manager.start_simulation()
            
        self.glosa_controller.start()
        
        self._notify_status("长春车路协同系统已启动", {
            "signal_manager": "active",
            "glosa_controller": "active",
            "st_planner": "ready"
        })
        
    def stop(self):
        self._is_running = False
        
        self.glosa_controller.stop()
        
        if self.v2x_manager:
            self.v2x_manager.stop_simulation()
            
        self._notify_status("长春车路协同系统已停止", {})
        
    def get_green_probability(self,
                               intersection_id: str,
                               distance_meters: float,
                               current_speed_mps: float = 8.33,
                               vehicle_id: str = "query") -> Optional[GreenLightProbability]:
        
        return self.probability_engine.calculate_green_probability(
            intersection_id,
            distance_meters,
            current_speed_mps,
            vehicle_id
        )
        
    def get_glosa_advisory(self,
                            intersection_id: str,
                            distance_meters: float,
                            current_speed_mps: float = 8.33) -> Optional[GLOSAAdvisory]:
        
        return self.probability_engine.calculate_optimal_speed_for_green(
            intersection_id,
            distance_meters,
            current_speed_mps
        )
        
    def plan_spatio_temporal_journey(self,
                                      origin: str,
                                      destination: str,
                                      start_time: datetime = None) -> Optional[SpatioTemporalPathResult]:
        
        return self.st_planner.plan_spatio_temporal_path(
            origin, destination, "shuttle", start_time
        )
        
    def get_comparison_report(self,
                                origin: str,
                                destination: str) -> Dict[str, Any]:
        
        return self.st_planner.compare_paths_without_spatio_temporal(origin, destination)
        
    def get_system_status(self) -> Dict[str, Any]:
        return {
            "is_running": self._is_running,
            "intersections_monitored": len(self.signal_manager.get_all_intersections()),
            "active_glosa_advisories": len(self.glosa_controller.get_active_advisories()),
            "intersections": {
                int_id: {
                    "name": self.signal_manager._intersection_configs.get(int_id, {}).get("name", int_id),
                    "signal_state": {
                        "phase": state.current_phase,
                        "time_remaining": state.time_remaining_seconds
                    } if (state := self.signal_manager.get_signal_state(int_id)) else None
                }
                for int_id in self.signal_manager.get_all_intersections()
            }
        }
        
    def register_spat_listener(self):
        if not self.v2x_manager:
            return
            
        class SPATSubscriber(type(self.v2x_manager).__bases__[0] if hasattr(self.v2x_manager, '__bases__') else object):
            def __init__(self, manager, signal_manager):
                self.manager = manager
                self.signal_manager = signal_manager
                
            def on_spat_received(self, message):
                self.signal_manager.update_from_spat(message)
                
        subscriber = type('DynamicSPATSubscriber', (), {
            'on_spat_received': lambda self, msg: self.signal_manager.update_from_spat(msg)
        })()
        
        subscriber.signal_manager = self.signal_manager
        
        if hasattr(self.v2x_manager, 'subscribe'):
            self.v2x_manager.subscribe(subscriber)
