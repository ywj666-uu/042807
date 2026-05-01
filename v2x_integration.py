#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
V2X 车路云一体化集成模块
========================
长春"双智"试点城市专属架构

核心特性：
1. V2X 消息接入：BSM、SPAT、MAP、RSI、RSM
2. 自动驾驶接驳调度
3. 多模式融合路径规划（地铁 + 自动驾驶接驳）
4. 车路云一体化协同
5. 时空窗协同路径规划
6. GLOSA 绿波车速引导

作者：城市脉搏团队 - 长春双智专供版
"""

import threading
import time
import json
import math
import random
from datetime import datetime, timedelta
from dataclasses import dataclass, field
from enum import Enum
from typing import Dict, List, Optional, Callable, Any, Tuple
from collections import defaultdict, deque
from abc import ABC, abstractmethod

try:
    from spatio_temporal_glosa import (
        SignalPhaseTimingManager,
        GreenLightProbabilityEngine,
        GLOSAController,
        SpatioTemporalPathPlanner,
        ChangchunV2XCoordinator,
        GLOSAAdvisory,
        GreenLightProbability,
        SpatioTemporalPathResult
    )
    SPATIO_TEMPORAL_AVAILABLE = True
except ImportError as e:
    SPATIO_TEMPORAL_AVAILABLE = False
    print(f"[V2XIntegration] 时空窗协同模块导入失败: {e}")


class V2XMessageType(Enum):
    BSM = "BSM"
    SPAT = "SPAT"
    MAP = "MAP"
    RSI = "RSI"
    RSM = "RSM"


class TransportMode(Enum):
    METRO = "metro"
    AUTONOMOUS_SHUTTLE = "autonomous_shuttle"
    ROBOTAXI = "robotaxi"
    WALKING = "walking"
    BICYCLE = "bicycle"


class AutonomousVehicleStatus(Enum):
    AVAILABLE = "available"
    EN_ROUTE = "en_route"
    PICKUP = "pickup"
    DROPOFF = "dropoff"
    CHARGING = "charging"
    MAINTENANCE = "maintenance"


class TrafficLightPhase(Enum):
    GREEN = "green"
    YELLOW = "yellow"
    RED = "red"
    FLASHING_YELLOW = "flashing_yellow"


@dataclass
class GeoLocation:
    latitude: float
    longitude: float
    altitude: float = 0.0
    
    def distance_to(self, other: 'GeoLocation') -> float:
        R = 6371.0
        
        lat1, lon1 = math.radians(self.latitude), math.radians(self.longitude)
        lat2, lon2 = math.radians(other.latitude), math.radians(other.longitude)
        
        dlon = lon2 - lon1
        dlat = lat2 - lat1
        
        a = math.sin(dlat / 2)**2 + math.cos(lat1) * math.cos(lat2) * math.sin(dlon / 2)**2
        c = 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))
        
        return R * c


@dataclass
class BSMMessage:
    msg_type: V2XMessageType = V2XMessageType.BSM
    vehicle_id: str = ""
    location: GeoLocation = field(default_factory=lambda: GeoLocation(0, 0))
    speed_mps: float = 0.0
    heading_deg: float = 0.0
    acceleration: float = 0.0
    brake_status: bool = False
    turn_signal: str = "none"
    size: Tuple[float, float, float] = (4.5, 1.8, 1.5)
    timestamp: datetime = field(default_factory=datetime.now)
    is_autonomous: bool = False
    vehicle_type: str = "passenger"
    
    def to_dict(self) -> Dict:
        return {
            "msg_type": self.msg_type.value,
            "vehicle_id": self.vehicle_id,
            "location": {
                "lat": self.location.latitude,
                "lon": self.location.longitude,
                "alt": self.location.altitude
            },
            "speed_mps": self.speed_mps,
            "speed_kmh": round(self.speed_mps * 3.6, 1),
            "heading_deg": self.heading_deg,
            "acceleration": self.acceleration,
            "brake_status": self.brake_status,
            "turn_signal": self.turn_signal,
            "is_autonomous": self.is_autonomous,
            "vehicle_type": self.vehicle_type,
            "timestamp": self.timestamp.isoformat()
        }


@dataclass
class SPATMessage:
    msg_type: V2XMessageType = V2XMessageType.SPAT
    intersection_id: str = ""
    location: GeoLocation = field(default_factory=lambda: GeoLocation(0, 0))
    approach_id: int = 0
    phase: TrafficLightPhase = TrafficLightPhase.RED
    time_remaining_seconds: float = 0.0
    min_end_time: float = 0.0
    max_end_time: float = 0.0
    likely_time: float = 0.0
    confidence: float = 1.0
    timestamp: datetime = field(default_factory=datetime.now)
    
    def to_dict(self) -> Dict:
        return {
            "msg_type": self.msg_type.value,
            "intersection_id": self.intersection_id,
            "approach_id": self.approach_id,
            "phase": self.phase.value,
            "time_remaining_seconds": round(self.time_remaining_seconds, 1),
            "confidence": self.confidence,
            "timestamp": self.timestamp.isoformat()
        }


@dataclass
class RSIMessage:
    msg_type: V2XMessageType = V2XMessageType.RSI
    rsi_id: str = ""
    event_type: str = ""
    description: str = ""
    location: GeoLocation = field(default_factory=lambda: GeoLocation(0, 0))
    radius_meters: float = 0.0
    priority: int = 0
    validity_start: datetime = field(default_factory=datetime.now)
    validity_end: Optional[datetime] = None
    timestamp: datetime = field(default_factory=datetime.now)
    
    RSIEvents = [
        "road_closure",
        "construction",
        "accident",
        "congestion",
        "weather_hazard",
        "speed_limit_change",
        "lane_closed",
        "emergency_vehicle_approaching"
    ]
    
    def to_dict(self) -> Dict:
        return {
            "msg_type": self.msg_type.value,
            "rsi_id": self.rsi_id,
            "event_type": self.event_type,
            "description": self.description,
            "location": {
                "lat": self.location.latitude,
                "lon": self.location.longitude
            },
            "radius_meters": self.radius_meters,
            "priority": self.priority,
            "timestamp": self.timestamp.isoformat()
        }


@dataclass
class AutonomousShuttle:
    vehicle_id: str
    status: AutonomousVehicleStatus
    location: GeoLocation
    heading_deg: float
    speed_mps: float
    battery_level: float
    capacity: int
    current_passengers: int
    route_id: Optional[str] = None
    next_stop: Optional[str] = None
    eta_to_next_stop: float = 0.0
    assigned_pickups: List[str] = field(default_factory=list)
    
    def to_dict(self) -> Dict:
        return {
            "vehicle_id": self.vehicle_id,
            "status": self.status.value,
            "location": {
                "lat": self.location.latitude,
                "lon": self.location.longitude
            },
            "speed_kmh": round(self.speed_mps * 3.6, 1),
            "battery_level": round(self.battery_level, 1),
            "passengers": f"{self.current_passengers}/{self.capacity}",
            "next_stop": self.next_stop,
            "eta_minutes": round(self.eta_to_next_stop / 60, 1) if self.eta_to_next_stop else None
        }


@dataclass
class ShuttleStop:
    stop_id: str
    name: str
    location: GeoLocation
    connected_metro_station: Optional[str] = None
    is_terminal: bool = False
    routes_served: List[str] = field(default_factory=list)
    
    def to_dict(self) -> Dict:
        return {
            "stop_id": self.stop_id,
            "name": self.name,
            "location": {
                "lat": self.location.latitude,
                "lon": self.location.longitude
            },
            "connected_metro": self.connected_metro_station,
            "is_terminal": self.is_terminal
        }


@dataclass
class ShuttleRoute:
    route_id: str
    name: str
    stops: List[str]
    metro_connections: List[Tuple[str, str]]
    operating_hours: Tuple[str, str] = ("06:00", "22:00")
    frequency_minutes: float = 10.0
    peak_frequency_minutes: float = 5.0
    distance_km: float = 0.0
    estimated_duration_minutes: float = 0.0
    
    def to_dict(self) -> Dict:
        return {
            "route_id": self.route_id,
            "name": self.name,
            "stops_count": len(self.stops),
            "metro_connections": [
                {"stop": m[0], "metro": m[1]} 
                for m in self.metro_connections
            ],
            "operating_hours": f"{self.operating_hours[0]} - {self.operating_hours[1]}",
            "frequency": f"{self.frequency_minutes}分钟/班",
            "peak_frequency": f"{self.peak_frequency_minutes}分钟/班(高峰)"
        }


@dataclass
class MultiModalLeg:
    mode: TransportMode
    from_location: str
    to_location: str
    from_geo: Optional[GeoLocation] = None
    to_geo: Optional[GeoLocation] = None
    distance_km: float = 0.0
    duration_minutes: float = 0.0
    wait_time_minutes: float = 0.0
    cost: float = 0.0
    comfort_score: float = 5.0
    route_details: Dict[str, Any] = field(default_factory=dict)
    vehicle_id: Optional[str] = None
    
    def to_dict(self) -> Dict:
        return {
            "mode": self.mode.value,
            "from": self.from_location,
            "to": self.to_location,
            "distance_km": round(self.distance_km, 2),
            "duration_minutes": round(self.duration_minutes, 1),
            "wait_time_minutes": round(self.wait_time_minutes, 1),
            "cost": round(self.cost, 2),
            "comfort_score": round(self.comfort_score, 1),
            "vehicle_id": self.vehicle_id
        }


@dataclass
class MultiModalPathResult:
    request_id: str
    total_legs: int
    legs: List[MultiModalLeg]
    total_distance_km: float
    total_duration_minutes: float
    total_wait_time_minutes: float
    total_cost: float
    overall_comfort_score: float
    recommended: bool = False
    timestamp: datetime = field(default_factory=datetime.now)
    
    def to_dict(self) -> Dict:
        return {
            "request_id": self.request_id,
            "total_legs": self.total_legs,
            "legs": [leg.to_dict() for leg in self.legs],
            "summary": {
                "total_distance_km": round(self.total_distance_km, 2),
                "total_duration_minutes": round(self.total_duration_minutes, 1),
                "total_wait_time_minutes": round(self.total_wait_time_minutes, 1),
                "total_cost": round(self.total_cost, 2),
                "comfort_score": round(self.overall_comfort_score, 1)
            },
            "recommended": self.recommended,
            "timestamp": self.timestamp.isoformat()
        }


class V2XDataSubscriber(ABC):
    @abstractmethod
    def on_bsm_received(self, message: BSMMessage):
        pass
    
    @abstractmethod
    def on_spat_received(self, message: SPATMessage):
        pass
    
    @abstractmethod
    def on_rsi_received(self, message: RSIMessage):
        pass


class V2XDataManager:
    
    def __init__(self):
        self._subscribers: List[V2XDataSubscriber] = []
        
        self._bsm_cache: Dict[str, deque] = defaultdict(lambda: deque(maxlen=100))
        self._spat_cache: Dict[str, deque] = defaultdict(lambda: deque(maxlen=50))
        self._rsi_cache: Dict[str, RSIMessage] = {}
        
        self._intersection_data: Dict[str, Dict] = {}
        
        self._lock = threading.RLock()
        self._is_running = False
        self._simulator_thread: Optional[threading.Thread] = None
        
        self._changchun_intersections = self._init_changchun_intersections()
        
    def _init_changchun_intersections(self) -> Dict[str, Dict]:
        return {
            "CC_INT_001": {
                "name": "人民广场",
                "location": GeoLocation(43.8868, 125.3245),
                "approaches": 4
            },
            "CC_INT_002": {
                "name": "解放大路与同志街",
                "location": GeoLocation(43.8789, 125.3189),
                "approaches": 4
            },
            "CC_INT_003": {
                "name": "自由大路与人民大街",
                "location": GeoLocation(43.8692, 125.3301),
                "approaches": 4
            },
            "CC_INT_004": {
                "name": "卫星路与前进大街",
                "location": GeoLocation(43.8321, 125.2876),
                "approaches": 4
            },
            "CC_INT_005": {
                "name": "东风大街与奔驰路",
                "location": GeoLocation(43.8543, 125.1987),
                "approaches": 4
            }
        }
    
    def subscribe(self, subscriber: V2XDataSubscriber):
        with self._lock:
            if subscriber not in self._subscribers:
                self._subscribers.append(subscriber)
                
    def unsubscribe(self, subscriber: V2XDataSubscriber):
        with self._lock:
            if subscriber in self._subscribers:
                self._subscribers.remove(subscriber)
    
    def publish_bsm(self, message: BSMMessage):
        with self._lock:
            self._bsm_cache[message.vehicle_id].append(message)
            subscribers = list(self._subscribers)
            
        for sub in subscribers:
            try:
                sub.on_bsm_received(message)
            except Exception as e:
                print(f"[V2XManager] BSM 订阅者错误: {e}")
    
    def publish_spat(self, message: SPATMessage):
        with self._lock:
            self._spat_cache[message.intersection_id].append(message)
            subscribers = list(self._subscribers)
            
        for sub in subscribers:
            try:
                sub.on_spat_received(message)
            except Exception as e:
                print(f"[V2XManager] SPAT 订阅者错误: {e}")
    
    def publish_rsi(self, message: RSIMessage):
        with self._lock:
            self._rsi_cache[message.rsi_id] = message
            subscribers = list(self._subscribers)
            
        for sub in subscribers:
            try:
                sub.on_rsi_received(message)
            except Exception as e:
                print(f"[V2XManager] RSI 订阅者错误: {e}")
    
    def get_vehicle_status(self, vehicle_id: str) -> Optional[BSMMessage]:
        with self._lock:
            if vehicle_id in self._bsm_cache and self._bsm_cache[vehicle_id]:
                return self._bsm_cache[vehicle_id][-1]
        return None
    
    def get_traffic_light_status(self, intersection_id: str) -> Optional[SPATMessage]:
        with self._lock:
            if intersection_id in self._spat_cache and self._spat_cache[intersection_id]:
                return self._spat_cache[intersection_id][-1]
        return None
    
    def get_active_rsi_events(self) -> List[RSIMessage]:
        with self._lock:
            now = datetime.now()
            active = []
            for rsi in self._rsi_cache.values():
                if rsi.validity_start <= now:
                    if rsi.validity_end is None or now <= rsi.validity_end:
                        active.append(rsi)
            return active
    
    def start_simulation(self):
        if self._is_running:
            return
            
        self._is_running = True
        self._simulator_thread = threading.Thread(
            target=self._simulation_loop,
            daemon=True
        )
        self._simulator_thread.start()
        
    def stop_simulation(self):
        self._is_running = False
        if self._simulator_thread:
            self._simulator_thread.join(timeout=2.0)
    
    def _simulation_loop(self):
        vehicle_counter = 0
        base_time = datetime.now()
        
        while self._is_running:
            try:
                elapsed = (datetime.now() - base_time).total_seconds()
                
                for i in range(3):
                    vehicle_id = f"AV_{(vehicle_counter + i) % 20:03d}"
                    
                    angle = (elapsed * 0.5 + i * 2.0) % (2 * math.pi)
                    radius = 0.01 + i * 0.002
                    
                    base_lat = 43.88
                    base_lon = 125.32
                    
                    msg = BSMMessage(
                        vehicle_id=vehicle_id,
                        location=GeoLocation(
                            base_lat + math.sin(angle) * radius,
                            base_lon + math.cos(angle) * radius
                        ),
                        speed_mps=8.0 + random.random() * 5.0,
                        heading_deg=(angle * 180 / math.pi) % 360,
                        is_autonomous=True,
                        vehicle_type="shuttle" if i == 0 else "robotaxi"
                    )
                    self.publish_bsm(msg)
                
                vehicle_counter += 3
                
                for int_id, int_data in self._changchun_intersections.items():
                    cycle_seconds = 60.0
                    cycle_pos = elapsed % cycle_seconds
                    
                    if cycle_pos < 25:
                        phase = TrafficLightPhase.GREEN
                        remaining = 25 - cycle_pos
                    elif cycle_pos < 28:
                        phase = TrafficLightPhase.YELLOW
                        remaining = 28 - cycle_pos
                    else:
                        phase = TrafficLightPhase.RED
                        remaining = cycle_seconds - cycle_pos
                    
                    spat = SPATMessage(
                        intersection_id=int_id,
                        location=int_data["location"],
                        approach_id=1,
                        phase=phase,
                        time_remaining_seconds=remaining,
                        confidence=0.95
                    )
                    self.publish_spat(spat)
                
                if random.random() < 0.01:
                    event_types = RSIMessage.RSIEvents
                    event_type = random.choice(event_types)
                    
                    rsi = RSIMessage(
                        rsi_id=f"RSI_{datetime.now().strftime('%Y%m%d%H%M%S')}",
                        event_type=event_type,
                        description=f"模拟{event_type}事件",
                        location=GeoLocation(
                            43.88 + (random.random() - 0.5) * 0.05,
                            125.32 + (random.random() - 0.5) * 0.05
                        ),
                        radius_meters=100.0,
                        priority=random.randint(0, 3),
                        validity_end=datetime.now() + timedelta(minutes=5)
                    )
                    self.publish_rsi(rsi)
                
                time.sleep(1.0)
                
            except Exception as e:
                print(f"[V2XSimulator] 错误: {e}")
                time.sleep(1.0)


class AutonomousShuttleManager:
    
    def __init__(self):
        self._shuttles: Dict[str, AutonomousShuttle] = {}
        self._stops: Dict[str, ShuttleStop] = {}
        self._routes: Dict[str, ShuttleRoute] = {}
        
        self._pickup_requests: Dict[str, Dict] = {}
        
        self._lock = threading.RLock()
        self._is_running = False
        self._dispatch_thread: Optional[threading.Thread] = None
        
        self._init_changchun_shuttle_data()
        
    def _init_changchun_shuttle_data(self):
        self._stops = {
            "SH_001": ShuttleStop(
                stop_id="SH_001",
                name="一汽总部",
                location=GeoLocation(43.8543, 125.1987),
                connected_metro_station="汽车广场",
                is_terminal=True
            ),
            "SH_002": ShuttleStop(
                stop_id="SH_002",
                name="一汽研发中心",
                location=GeoLocation(43.8567, 125.2034),
                connected_metro_station=None
            ),
            "SH_003": ShuttleStop(
                stop_id="SH_003",
                name="东风大街",
                location=GeoLocation(43.8521, 125.2102),
                connected_metro_station=None
            ),
            "SH_004": ShuttleStop(
                stop_id="SH_004",
                name="汽车广场地铁站",
                location=GeoLocation(43.8478, 125.2189),
                connected_metro_station="汽车广场",
                is_terminal=True
            ),
            "SH_005": ShuttleStop(
                stop_id="SH_005",
                name="人民广场",
                location=GeoLocation(43.8868, 125.3245),
                connected_metro_station="人民广场",
                is_terminal=True
            ),
            "SH_006": ShuttleStop(
                stop_id="SH_006",
                name="重庆路商圈",
                location=GeoLocation(43.8823, 125.3289),
                connected_metro_station=None
            ),
            "SH_007": ShuttleStop(
                stop_id="SH_007",
                name="长春站",
                location=GeoLocation(43.9012, 125.3356),
                connected_metro_station="长春站",
                is_terminal=True
            )
        }
        
        self._routes = {
            "SR_001": ShuttleRoute(
                route_id="SR_001",
                name="一汽厂区接驳线",
                stops=["SH_001", "SH_002", "SH_003", "SH_004"],
                metro_connections=[
                    ("SH_001", "汽车广场"),
                    ("SH_004", "汽车广场")
                ],
                operating_hours=("06:00", "22:00"),
                frequency_minutes=10.0,
                peak_frequency_minutes=5.0,
                distance_km=5.2,
                estimated_duration_minutes=15
            ),
            "SR_002": ShuttleRoute(
                route_id="SR_002",
                name="市中心环线",
                stops=["SH_005", "SH_006", "SH_007"],
                metro_connections=[
                    ("SH_005", "人民广场"),
                    ("SH_007", "长春站")
                ],
                operating_hours=("07:00", "21:00"),
                frequency_minutes=15.0,
                peak_frequency_minutes=8.0,
                distance_km=8.5,
                estimated_duration_minutes=25
            )
        }
        
        for i in range(6):
            shuttle_id = f"SHUTTLE_{i:02d}"
            route = self._routes["SR_001"] if i < 4 else self._routes["SR_002"]
            first_stop = route.stops[0]
            stop = self._stops[first_stop]
            
            self._shuttles[shuttle_id] = AutonomousShuttle(
                vehicle_id=shuttle_id,
                status=AutonomousVehicleStatus.AVAILABLE,
                location=stop.location,
                heading_deg=0.0,
                speed_mps=0.0,
                battery_level=95.0 - i * 3.0,
                capacity=8,
                current_passengers=0,
                route_id=route.route_id
            )
    
    def register_shuttle(self, shuttle: AutonomousShuttle):
        with self._lock:
            self._shuttles[shuttle.vehicle_id] = shuttle
            
    def get_all_shuttles(self) -> List[AutonomousShuttle]:
        with self._lock:
            return list(self._shuttles.values())
            
    def get_available_shuttles(self) -> List[AutonomousShuttle]:
        with self._lock:
            return [
                s for s in self._shuttles.values()
                if s.status == AutonomousVehicleStatus.AVAILABLE
            ]
            
    def get_shuttles_by_route(self, route_id: str) -> List[AutonomousShuttle]:
        with self._lock:
            return [
                s for s in self._shuttles.values()
                if s.route_id == route_id
            ]
            
    def get_all_stops(self) -> List[ShuttleStop]:
        with self._lock:
            return list(self._stops.values())
            
    def get_all_routes(self) -> List[ShuttleRoute]:
        with self._lock:
            return list(self._routes.values())
            
    def get_metro_connected_stops(self) -> List[ShuttleStop]:
        with self._lock:
            return [
                s for s in self._stops.values()
                if s.connected_metro_station is not None
            ]
    
    def request_pickup(self,
                        from_stop_id: str,
                        to_stop_id: str,
                        passenger_count: int = 1) -> Dict[str, Any]:
        with self._lock:
            if from_stop_id not in self._stops or to_stop_id not in self._stops:
                return {"success": False, "reason": "invalid_stop_id"}
                
            from_stop = self._stops[from_stop_id]
            to_stop = self._stops[to_stop_id]
            
            available_shuttles = self.get_available_shuttles()
            
            best_shuttle = None
            best_distance = float('inf')
            
            for shuttle in available_shuttles:
                if shuttle.capacity - shuttle.current_passengers >= passenger_count:
                    distance = shuttle.location.distance_to(from_stop.location)
                    if distance < best_distance:
                        best_distance = distance
                        best_shuttle = shuttle
                        
            if not best_shuttle:
                return {
                    "success": False,
                    "reason": "no_available_shuttle",
                    "message": "暂无可用接驳车，请稍后再试"
                }
                
            request_id = f"REQ_{datetime.now().strftime('%Y%m%d%H%M%S')}"
            
            self._pickup_requests[request_id] = {
                "request_id": request_id,
                "from_stop_id": from_stop_id,
                "to_stop_id": to_stop_id,
                "passenger_count": passenger_count,
                "assigned_shuttle_id": best_shuttle.vehicle_id,
                "status": "confirmed",
                "request_time": datetime.now()
            }
            
            best_shuttle.status = AutonomousVehicleStatus.PICKUP
            best_shuttle.next_stop = from_stop.name
            best_shuttle.assigned_pickups.append(request_id)
            
            eta_minutes = max(2, int(best_distance / 0.008))
            
            return {
                "success": True,
                "request_id": request_id,
                "assigned_shuttle": {
                    "vehicle_id": best_shuttle.vehicle_id,
                    "battery_level": round(best_shuttle.battery_level, 1)
                },
                "from_stop": from_stop.name,
                "to_stop": to_stop.name,
                "eta_minutes": eta_minutes,
                "message": f"接驳车已分配，预计 {eta_minutes} 分钟后到达"
            }
    
    def start_dispatch(self):
        if self._is_running:
            return
            
        self._is_running = True
        self._dispatch_thread = threading.Thread(
            target=self._dispatch_loop,
            daemon=True
        )
        self._dispatch_thread.start()
        
    def stop_dispatch(self):
        self._is_running = False
        if self._dispatch_thread:
            self._dispatch_thread.join(timeout=2.0)
            
    def _dispatch_loop(self):
        while self._is_running:
            try:
                with self._lock:
                    for shuttle in self._shuttles.values():
                        if shuttle.status == AutonomousVehicleStatus.AVAILABLE:
                            shuttle.speed_mps = 0.0
                        elif shuttle.status in [AutonomousVehicleStatus.PICKUP, AutonomousVehicleStatus.EN_ROUTE]:
                            shuttle.speed_mps = 5.0 + random.random() * 3.0
                            shuttle.battery_level = max(0, shuttle.battery_level - 0.01)
                            
                            delta = 0.0001 * (1 + random.random())
                            shuttle.location.latitude += (random.random() - 0.5) * delta
                            shuttle.location.longitude += (random.random() - 0.5) * delta
                            
                time.sleep(1.0)
                
            except Exception as e:
                print(f"[ShuttleDispatch] 错误: {e}")
                time.sleep(1.0)


class MultiModalPathPlanner:
    
    def __init__(self,
                 metro_path_recommender=None,
                 shuttle_manager: AutonomousShuttleManager = None,
                 v2x_manager: V2XDataManager = None):
        
        self.metro_recommender = metro_path_recommender
        self.shuttle_manager = shuttle_manager or AutonomousShuttleManager()
        self.v2x_manager = v2x_manager or V2XDataManager()
        
        self._metro_to_shuttle_map: Dict[str, List[str]] = {}
        self._init_mappings()
        
        self._request_counter = 0
        
    def _init_mappings(self):
        if self.shuttle_manager:
            for stop in self.shuttle_manager.get_metro_connected_stops():
                if stop.connected_metro_station:
                    metro_station = stop.connected_metro_station
                    if metro_station not in self._metro_to_shuttle_map:
                        self._metro_to_shuttle_map[metro_station] = []
                    self._metro_to_shuttle_map[metro_station].append(stop.stop_id)
    
    def plan_journey(self,
                      origin_location: str,
                      destination_location: str,
                      origin_is_metro: bool = False,
                      dest_is_metro: bool = False,
                      time_preference: str = "fastest",
                      max_walk_km: float = 1.0) -> List[MultiModalPathResult]:
        
        results = []
        
        if origin_is_metro and dest_is_metro:
            metro_only = self._plan_metro_only(origin_location, destination_location)
            if metro_only:
                results.append(metro_only)
                
            multi_modal = self._plan_multi_modal(
                origin_location, destination_location, 
                origin_is_metro, dest_is_metro
            )
            if multi_modal:
                results.append(multi_modal)
                
        else:
            multi_modal = self._plan_multi_modal(
                origin_location, destination_location,
                origin_is_metro, dest_is_metro
            )
            if multi_modal:
                results.append(multi_modal)
                
        results.sort(key=lambda x: x.total_duration_minutes if time_preference == "fastest" else x.overall_comfort_score,
                     reverse=(time_preference == "comfort"))
        
        if results:
            results[0].recommended = True
            
        return results
    
    def _plan_metro_only(self,
                          origin_station: str,
                          dest_station: str) -> Optional[MultiModalPathResult]:
        if not self.metro_recommender:
            return None
            
        try:
            recommendations = self.metro_recommender.recommend_paths(
                origin_station, dest_station, "平峰"
            )
            
            if not recommendations:
                return None
                
            best = recommendations[0]
            result = best["result"]
            
            leg = MultiModalLeg(
                mode=TransportMode.METRO,
                from_location=origin_station,
                to_location=dest_station,
                distance_km=result.get("total_distance", 0),
                duration_minutes=result.get("estimated_time", 30),
                wait_time_minutes=3.0,
                cost=result.get("total_distance", 0) * 0.5,
                comfort_score=result.get("comfort_score", 5.0),
                route_details={"path": result.get("path", [])}
            )
            
            self._request_counter += 1
            
            return MultiModalPathResult(
                request_id=f"MM_{self._request_counter:06d}",
                total_legs=1,
                legs=[leg],
                total_distance_km=leg.distance_km,
                total_duration_minutes=leg.duration_minutes + leg.wait_time_minutes,
                total_wait_time_minutes=leg.wait_time_minutes,
                total_cost=leg.cost,
                overall_comfort_score=leg.comfort_score
            )
            
        except Exception as e:
            print(f"[MultiModal] 地铁规划错误: {e}")
            return None
    
    def _plan_multi_modal(self,
                           origin: str,
                           destination: str,
                           origin_is_metro: bool,
                           dest_is_metro: bool) -> Optional[MultiModalPathResult]:
        
        legs: List[MultiModalLeg] = []
        total_distance = 0.0
        total_duration = 0.0
        total_wait = 0.0
        total_cost = 0.0
        
        current_mode: TransportMode
        current_leg: Optional[MultiModalLeg] = None
        
        if not origin_is_metro:
            origin_stop = self._find_nearest_shuttle_stop(origin)
            if not origin_stop:
                return None
                
            metro_station = origin_stop.connected_metro_station
            
            shuttle_leg = MultiModalLeg(
                mode=TransportMode.AUTONOMOUS_SHUTTLE,
                from_location=origin,
                to_location=metro_station or origin_stop.name,
                from_geo=origin_stop.location,
                distance_km=0.5,
                duration_minutes=10.0,
                wait_time_minutes=5.0,
                cost=2.0,
                comfort_score=8.0
            )
            legs.append(shuttle_leg)
            total_distance += shuttle_leg.distance_km
            total_duration += shuttle_leg.duration_minutes
            total_wait += shuttle_leg.wait_time_minutes
            total_cost += shuttle_leg.cost
            
            metro_origin = metro_station or "汽车广场"
        else:
            metro_origin = origin
            
        if not dest_is_metro:
            dest_stop = self._find_nearest_shuttle_stop(destination)
            if not dest_stop:
                dest_metro = "人民广场"
            else:
                dest_metro = dest_stop.connected_metro_station or "人民广场"
        else:
            dest_metro = destination
            
        if metro_origin != dest_metro and self.metro_recommender:
            try:
                recommendations = self.metro_recommender.recommend_paths(
                    metro_origin, dest_metro, "平峰"
                )
                if recommendations:
                    best = recommendations[0]
                    result = best["result"]
                    
                    metro_leg = MultiModalLeg(
                        mode=TransportMode.METRO,
                        from_location=metro_origin,
                        to_location=dest_metro,
                        distance_km=result.get("total_distance", 0),
                        duration_minutes=result.get("estimated_time", 20),
                        wait_time_minutes=3.0,
                        cost=result.get("total_distance", 0) * 0.5,
                        comfort_score=result.get("comfort_score", 5.0),
                        route_details={"path": result.get("path", [])}
                    )
                    legs.append(metro_leg)
                    total_distance += metro_leg.distance_km
                    total_duration += metro_leg.duration_minutes
                    total_wait += metro_leg.wait_time_minutes
                    total_cost += metro_leg.cost
                    
            except Exception as e:
                print(f"[MultiModal] 地铁段规划错误: {e}")
        
        if not dest_is_metro:
            dest_stop = self._find_nearest_shuttle_stop(destination)
            if dest_stop:
                shuttle_leg = MultiModalLeg(
                    mode=TransportMode.AUTONOMOUS_SHUTTLE,
                    from_location=dest_metro,
                    to_location=destination,
                    to_geo=dest_stop.location,
                    distance_km=0.8,
                    duration_minutes=12.0,
                    wait_time_minutes=5.0,
                    cost=2.0,
                    comfort_score=7.5
                )
                legs.append(shuttle_leg)
                total_distance += shuttle_leg.distance_km
                total_duration += shuttle_leg.duration_minutes
                total_wait += shuttle_leg.wait_time_minutes
                total_cost += shuttle_leg.cost
        
        if not legs:
            return None
            
        avg_comfort = sum(leg.comfort_score for leg in legs) / len(legs)
        
        self._request_counter += 1
        
        return MultiModalPathResult(
            request_id=f"MM_{self._request_counter:06d}",
            total_legs=len(legs),
            legs=legs,
            total_distance_km=total_distance,
            total_duration_minutes=total_duration + total_wait,
            total_wait_time_minutes=total_wait,
            total_cost=total_cost,
            overall_comfort_score=avg_comfort
        )
    
    def _find_nearest_shuttle_stop(self, location_name: str) -> Optional[ShuttleStop]:
        if not self.shuttle_manager:
            return None
            
        stops = self.shuttle_manager.get_all_stops()
        if not stops:
            return None
            
        for stop in stops:
            if location_name in stop.name or stop.name in location_name:
                return stop
                
        return stops[0]
    
    def get_shuttle_eta(self, stop_id: str) -> Dict[str, Any]:
        if not self.shuttle_manager:
            return {"success": False, "reason": "no_shuttle_manager"}
            
        stop = self.shuttle_manager._stops.get(stop_id)
        if not stop:
            return {"success": False, "reason": "invalid_stop_id"}
            
        shuttles = self.shuttle_manager.get_all_shuttles()
        
        available = []
        for shuttle in shuttles:
            if shuttle.status in [
                AutonomousVehicleStatus.AVAILABLE,
                AutonomousVehicleStatus.PICKUP,
                AutonomousVehicleStatus.EN_ROUTE
            ]:
                distance = shuttle.location.distance_to(stop.location)
                eta_minutes = max(1, int(distance / 0.008))
                
                available.append({
                    "vehicle_id": shuttle.vehicle_id,
                    "status": shuttle.status.value,
                    "distance_km": round(distance, 3),
                    "eta_minutes": eta_minutes,
                    "battery_level": round(shuttle.battery_level, 1),
                    "available_seats": shuttle.capacity - shuttle.current_passengers
                })
        
        available.sort(key=lambda x: x["eta_minutes"])
        
        return {
            "success": True,
            "stop_id": stop_id,
            "stop_name": stop.name,
            "metro_connection": stop.connected_metro_station,
            "arriving_shuttles": available[:5],
            "next_eta_minutes": available[0]["eta_minutes"] if available else None
        }
    
    def get_traffic_situation(self, location: GeoLocation) -> Dict[str, Any]:
        if not self.v2x_manager:
            return {"success": False, "reason": "no_v2x_manager"}
            
        intersections = []
        for int_id, int_data in self.v2x_manager._changchun_intersections.items():
            int_loc = int_data["location"]
            distance = location.distance_to(int_loc)
            
            if distance < 2.0:
                spat = self.v2x_manager.get_traffic_light_status(int_id)
                intersections.append({
                    "intersection_id": int_id,
                    "name": int_data["name"],
                    "distance_km": round(distance, 2),
                    "current_phase": spat.phase.value if spat else "unknown",
                    "time_remaining_seconds": round(spat.time_remaining_seconds, 1) if spat else None
                })
        
        rsi_events = self.v2x_manager.get_active_rsi_events()
        nearby_events = []
        for event in rsi_events:
            distance = location.distance_to(event.location)
            if distance < 1.0:
                nearby_events.append({
                    "event_id": event.rsi_id,
                    "event_type": event.event_type,
                    "description": event.description,
                    "distance_km": round(distance, 2),
                    "priority": event.priority
                })
        
        return {
            "success": True,
            "nearby_intersections": intersections,
            "active_events": nearby_events
        }


class ChangchunSmartCityIntegration:
    
    def __init__(self, metro_app=None):
        self.metro_app = metro_app
        
        self.v2x_manager = V2XDataManager()
        self.shuttle_manager = AutonomousShuttleManager()
        
        self.multi_modal_planner = MultiModalPathPlanner(
            metro_path_recommender=getattr(metro_app, 'path_recommender', None),
            shuttle_manager=self.shuttle_manager,
            v2x_manager=self.v2x_manager
        )
        
        self.spatio_temporal_coordinator: Optional[ChangchunV2XCoordinator] = None
        self._init_spatio_temporal()
        
        self._is_running = False
        self._status_callbacks: List[Callable] = []
        
    def _init_spatio_temporal(self):
        if not SPATIO_TEMPORAL_AVAILABLE:
            return
            
        self.spatio_temporal_coordinator = ChangchunV2XCoordinator(
            v2x_manager=self.v2x_manager,
            shuttle_manager=self.shuttle_manager,
            base_planner=self.multi_modal_planner
        )
        
    def register_status_callback(self, callback: Callable):
        if callback not in self._status_callbacks:
            self._status_callbacks.append(callback)
            
    def _notify_status(self, message: str, data: Dict = None):
        for callback in self._status_callbacks:
            try:
                callback(message, data or {})
            except Exception as e:
                print(f"[ChangchunIntegration] 状态回调错误: {e}")
    
    def start(self):
        if self._is_running:
            return
            
        self._is_running = True
        
        self.v2x_manager.start_simulation()
        self.shuttle_manager.start_dispatch()
        
        if self.spatio_temporal_coordinator:
            self.spatio_temporal_coordinator.start()
            self._notify_status("长春双智试点集成已启动", {
                "v2x": "running",
                "shuttle_dispatch": "running",
                "spatio_temporal": "active",
                "glosa_controller": "active"
            })
        else:
            self._notify_status("长春双智试点集成已启动", {
                "v2x": "running",
                "shuttle_dispatch": "running",
                "spatio_temporal": "unavailable"
            })
        
    def stop(self):
        self._is_running = False
        
        if self.spatio_temporal_coordinator:
            self.spatio_temporal_coordinator.stop()
            
        self.v2x_manager.stop_simulation()
        self.shuttle_manager.stop_dispatch()
        
        self._notify_status("长春双智试点集成已停止", {})
    
    def get_system_status(self) -> Dict[str, Any]:
        shuttles = self.shuttle_manager.get_all_shuttles()
        available = self.shuttle_manager.get_available_shuttles()
        
        status = {
            "is_running": self._is_running,
            "shuttles": {
                "total": len(shuttles),
                "available": len(available),
                "details": [s.to_dict() for s in shuttles]
            },
            "routes": [r.to_dict() for r in self.shuttle_manager.get_all_routes()],
            "stops": [s.to_dict() for s in self.shuttle_manager.get_all_stops()]
        }
        
        if self.spatio_temporal_coordinator:
            st_status = self.spatio_temporal_coordinator.get_system_status()
            status["spatio_temporal"] = st_status
            
        return status
    
    def request_shuttle_pickup(self,
                                from_stop_name: str,
                                to_stop_name: str,
                                passengers: int = 1) -> Dict[str, Any]:
        from_stop_id = None
        to_stop_id = None
        
        for stop in self.shuttle_manager.get_all_stops():
            if from_stop_name in stop.name or stop.name in from_stop_name:
                from_stop_id = stop.stop_id
            if to_stop_name in stop.name or stop.name in to_stop_name:
                to_stop_id = stop.stop_id
                
        if not from_stop_id or not to_stop_id:
            return {
                "success": False,
                "reason": "stop_not_found",
                "message": "未找到指定站点，请确认站点名称"
            }
            
        return self.shuttle_manager.request_pickup(from_stop_id, to_stop_id, passengers)
    
    def plan_multimodal_journey(self,
                                 origin: str,
                                 destination: str,
                                 origin_is_metro: bool = False,
                                 dest_is_metro: bool = False,
                                 preference: str = "fastest") -> List[Dict]:
        
        results = self.multi_modal_planner.plan_journey(
            origin, destination,
            origin_is_metro, dest_is_metro,
            preference
        )
        
        return [r.to_dict() for r in results]
    
    def plan_spatio_temporal_journey(self,
                                      origin: str,
                                      destination: str,
                                      include_comparison: bool = True) -> Dict[str, Any]:
        
        if not self.spatio_temporal_coordinator:
            return {
                "success": False,
                "reason": "spatio_temporal_unavailable",
                "message": "时空窗协同模块未加载"
            }
            
        st_result = self.spatio_temporal_coordinator.plan_spatio_temporal_journey(
            origin, destination
        )
        
        if not st_result:
            return {
                "success": False,
                "reason": "planning_failed",
                "message": "时空窗路径规划失败"
            }
            
        result = {
            "success": True,
            "spatio_temporal_path": st_result.to_dict()
        }
        
        if include_comparison:
            comparison = self.spatio_temporal_coordinator.get_comparison_report(
                origin, destination
            )
            result["comparison"] = comparison
            
        return result
    
    def get_green_light_probability(self,
                                     intersection_id: str,
                                     distance_meters: float,
                                     current_speed_mps: float = 8.33,
                                     vehicle_id: str = "query") -> Dict[str, Any]:
        
        if not self.spatio_temporal_coordinator:
            return {
                "success": False,
                "reason": "spatio_temporal_unavailable",
                "message": "时空窗协同模块未加载"
            }
            
        prob = self.spatio_temporal_coordinator.get_green_probability(
            intersection_id, distance_meters, current_speed_mps, vehicle_id
        )
        
        return {
            "success": True,
            "green_light_probability": prob.to_dict()
        }
    
    def get_glosa_advisory(self,
                            intersection_id: str,
                            distance_meters: float,
                            current_speed_mps: float = 8.33) -> Dict[str, Any]:
        
        if not self.spatio_temporal_coordinator:
            return {
                "success": False,
                "reason": "spatio_temporal_unavailable",
                "message": "时空窗协同模块未加载"
            }
            
        advisory = self.spatio_temporal_coordinator.get_glosa_advisory(
            intersection_id, distance_meters, current_speed_mps
        )
        
        if advisory:
            return {
                "success": True,
                "glosa_advisory": advisory.to_dict()
            }
        else:
            return {
                "success": False,
                "reason": "no_advisory_available",
                "message": "无法获取 GLOSA 建议"
            }
    
    def get_active_glosa_advisories(self) -> Dict[str, Any]:
        
        if not self.spatio_temporal_coordinator:
            return {
                "success": False,
                "reason": "spatio_temporal_unavailable"
            }
            
        advisories = self.spatio_temporal_coordinator.glosa_controller.get_active_advisories()
        
        return {
            "success": True,
            "active_advisories_count": len(advisories),
            "advisories": [a.to_dict() for a in advisories]
        }
    
    def get_shuttle_eta_at_stop(self, stop_name: str) -> Dict[str, Any]:
        stop_id = None
        for stop in self.shuttle_manager.get_all_stops():
            if stop_name in stop.name or stop.name in stop_name:
                stop_id = stop.stop_id
                break
                
        if not stop_id:
            return {"success": False, "reason": "stop_not_found"}
            
        return self.multi_modal_planner.get_shuttle_eta(stop_id)


class V2XSPATSubscriber(V2XDataSubscriber):
    
    def __init__(self, signal_manager: SignalPhaseTimingManager):
        self.signal_manager = signal_manager
        
    def on_bsm_received(self, message: BSMMessage):
        pass
        
    def on_spat_received(self, message: SPATMessage):
        if SPATIO_TEMPORAL_AVAILABLE:
            self.signal_manager.update_from_spat(message)
            
    def on_rsi_received(self, message: RSIMessage):
        pass
