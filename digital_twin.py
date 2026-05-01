#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
数字孪生城市交通模块
====================
长春智慧城市数字孪生体

核心特性：
1. 3D 城市模型数据结构
2. 实时状态同步引擎
3. Unity/Blender 接口适配器
4. 沉浸式体验接口
5. 交通状态可视化映射

作者：城市脉搏团队 - 数字孪生版
"""

import threading
import time
import json
import math
from datetime import datetime, timedelta
from dataclasses import dataclass, field, asdict
from enum import Enum
from typing import Dict, List, Optional, Callable, Any, Tuple
from collections import defaultdict, deque
from abc import ABC, abstractmethod
import uuid


class TwinLayerType(Enum):
    TERRAIN = "terrain"
    BUILDINGS = "buildings"
    ROADS = "roads"
    METRO = "metro"
    TRAFFIC = "traffic"
    SENSORS = "sensors"
    WEATHER = "weather"


class TwinEntityType(Enum):
    METRO_STATION = "metro_station"
    METRO_TRAIN = "metro_train"
    ROAD_INTERSECTION = "road_intersection"
    AUTONOMOUS_VEHICLE = "autonomous_vehicle"
    SHUTTLE_STOP = "shuttle_stop"
    SENSOR_NODE = "sensor_node"
    CAMERA = "camera"
    WEATHER_STATION = "weather_station"


class TwinEntityStatus(Enum):
    ACTIVE = "active"
    INACTIVE = "inactive"
    MAINTENANCE = "maintenance"
    ALERT = "alert"
    CRITICAL = "critical"


@dataclass
class Vector3D:
    x: float = 0.0
    y: float = 0.0
    z: float = 0.0
    
    def to_tuple(self) -> Tuple[float, float, float]:
        return (self.x, self.y, self.z)
    
    def to_list(self) -> List[float]:
        return [self.x, self.y, self.z]
    
    def distance_to(self, other: 'Vector3D') -> float:
        return math.sqrt(
            (self.x - other.x)**2 +
            (self.y - other.y)**2 +
            (self.z - other.z)**2
        )


@dataclass
class GeoCoordinate:
    latitude: float
    longitude: float
    altitude: float = 0.0
    
    def to_vector3d(self, origin_lat: float = 43.88, origin_lon: float = 125.32) -> Vector3D:
        R = 6371000.0
        
        x = (self.longitude - origin_lon) * math.cos(math.radians(origin_lat)) * R
        y = self.altitude
        z = (self.latitude - origin_lat) * R
        
        return Vector3D(x=x, y=y, z=z)


@dataclass
class ColorRGB:
    r: int = 255
    g: int = 255
    b: int = 255
    a: float = 1.0
    
    def to_hex(self) -> str:
        return f"#{self.r:02x}{self.g:02x}{self.b:02x}"
    
    def to_list(self) -> List[float]:
        return [self.r/255.0, self.g/255.0, self.b/255.0, self.a]


@dataclass
class TwinMaterial:
    material_id: str
    name: str
    color: ColorRGB = field(default_factory=ColorRGB)
    metallic: float = 0.0
    roughness: float = 0.5
    transparent: bool = False
    opacity: float = 1.0
    texture_uri: Optional[str] = None


@dataclass
class TwinMesh:
    mesh_id: str
    mesh_type: str
    vertices: List[Vector3D] = field(default_factory=list)
    triangles: List[int] = field(default_factory=list)
    normals: List[Vector3D] = field(default_factory=list)
    uvs: List[Tuple[float, float]] = field(default_factory=list)
    material_id: Optional[str] = None
    
    def to_dict(self) -> Dict:
        return {
            "mesh_id": self.mesh_id,
            "mesh_type": self.mesh_type,
            "vertices": [v.to_list() for v in self.vertices],
            "triangles": self.triangles,
            "normals": [n.to_list() for n in self.normals],
            "material_id": self.material_id
        }


@dataclass
class TwinTransform:
    position: Vector3D = field(default_factory=Vector3D)
    rotation: Vector3D = field(default_factory=Vector3D)
    scale: Vector3D = field(default_factory=lambda: Vector3D(1.0, 1.0, 1.0))
    
    def to_dict(self) -> Dict:
        return {
            "position": self.position.to_list(),
            "rotation": self.rotation.to_list(),
            "scale": self.scale.to_list()
        }


@dataclass
class TwinEntityState:
    entity_id: str
    status: TwinEntityStatus
    transform: TwinTransform
    timestamp: datetime = field(default_factory=datetime.now)
    velocity: Optional[Vector3D] = None
    acceleration: Optional[Vector3D] = None
    custom_properties: Dict[str, Any] = field(default_factory=dict)
    
    def to_dict(self) -> Dict:
        return {
            "entity_id": self.entity_id,
            "status": self.status.value,
            "transform": self.transform.to_dict(),
            "timestamp": self.timestamp.isoformat(),
            "velocity": self.velocity.to_list() if self.velocity else None,
            "custom_properties": self.custom_properties
        }


@dataclass
class TwinEntity:
    entity_id: str
    entity_type: TwinEntityType
    name: str
    description: str = ""
    layer: TwinLayerType = TwinLayerType.TRAFFIC
    
    geo_coordinate: Optional[GeoCoordinate] = None
    transform: TwinTransform = field(default_factory=TwinTransform)
    
    mesh: Optional[TwinMesh] = None
    material: Optional[TwinMaterial] = None
    parent_id: Optional[str] = None
    children_ids: List[str] = field(default_factory=list)
    
    current_state: TwinEntityState = field(
        default_factory=lambda: TwinEntityState(
            entity_id="",
            status=TwinEntityStatus.INACTIVE,
            transform=TwinTransform()
        )
    )
    state_history: deque = field(default_factory=lambda: deque(maxlen=100))
    
    is_animated: bool = False
    animation_speed: float = 1.0
    
    tags: List[str] = field(default_factory=list)
    custom_data: Dict[str, Any] = field(default_factory=dict)
    
    def update_state(self, new_state: TwinEntityState):
        new_state.entity_id = self.entity_id
        self.state_history.append(self.current_state)
        self.current_state = new_state
        self.transform = new_state.transform
        
    def get_state_at(self, timestamp: datetime) -> Optional[TwinEntityState]:
        for state in reversed(self.state_history):
            if state.timestamp <= timestamp:
                return state
        return None
    
    def to_dict(self) -> Dict:
        return {
            "entity_id": self.entity_id,
            "entity_type": self.entity_type.value,
            "name": self.name,
            "description": self.description,
            "layer": self.layer.value,
            "geo_coordinate": {
                "lat": self.geo_coordinate.latitude,
                "lon": self.geo_coordinate.longitude,
                "alt": self.geo_coordinate.altitude
            } if self.geo_coordinate else None,
            "transform": self.transform.to_dict(),
            "current_state": self.current_state.to_dict(),
            "is_animated": self.is_animated,
            "animation_speed": self.animation_speed,
            "tags": self.tags,
            "custom_data": self.custom_data
        }


@dataclass
class TwinScene:
    scene_id: str
    name: str
    description: str = ""
    
    origin_coordinate: GeoCoordinate = field(
        default_factory=lambda: GeoCoordinate(43.88, 125.32, 0.0)
    )
    
    entities: Dict[str, TwinEntity] = field(default_factory=dict)
    materials: Dict[str, TwinMaterial] = field(default_factory=dict)
    
    skybox_uri: Optional[str] = None
    lighting_config: Dict[str, Any] = field(default_factory=dict)
    physics_enabled: bool = False
    
    creation_time: datetime = field(default_factory=datetime.now)
    last_modified: datetime = field(default_factory=datetime.now)
    
    def add_entity(self, entity: TwinEntity) -> bool:
        if entity.entity_id in self.entities:
            return False
        self.entities[entity.entity_id] = entity
        self.last_modified = datetime.now()
        return True
    
    def remove_entity(self, entity_id: str) -> bool:
        if entity_id not in self.entities:
            return False
        del self.entities[entity_id]
        self.last_modified = datetime.now()
        return True
    
    def get_entities_by_type(self, entity_type: TwinEntityType) -> List[TwinEntity]:
        return [
            e for e in self.entities.values()
            if e.entity_type == entity_type
        ]
    
    def get_entities_by_layer(self, layer: TwinLayerType) -> List[TwinEntity]:
        return [
            e for e in self.entities.values()
            if e.layer == layer
        ]
    
    def get_entity_by_id(self, entity_id: str) -> Optional[TwinEntity]:
        return self.entities.get(entity_id)
    
    def get_entities_with_tag(self, tag: str) -> List[TwinEntity]:
        return [
            e for e in self.entities.values()
            if tag in e.tags
        ]
    
    def to_dict(self) -> Dict:
        return {
            "scene_id": self.scene_id,
            "name": self.name,
            "description": self.description,
            "origin": {
                "lat": self.origin_coordinate.latitude,
                "lon": self.origin_coordinate.longitude
            },
            "entity_count": len(self.entities),
            "entities": {k: v.to_dict() for k, v in self.entities.items()},
            "creation_time": self.creation_time.isoformat(),
            "last_modified": self.last_modified.isoformat()
        }


class TwinStateSyncEngine:
    
    def __init__(self, scene: TwinScene):
        self.scene = scene
        
        self._subscribers: Dict[str, List[Callable]] = defaultdict(list)
        self._global_subscribers: List[Callable] = []
        
        self._is_running = False
        self._sync_thread: Optional[threading.Thread] = None
        self._lock = threading.RLock()
        
        self._state_updates: deque = deque(maxlen=1000)
        self._sync_interval_seconds: float = 0.1
        
        self._entity_animators: Dict[str, Callable] = {}
        
    def subscribe_to_entity(self, entity_id: str, callback: Callable):
        with self._lock:
            if callback not in self._subscribers[entity_id]:
                self._subscribers[entity_id].append(callback)
                
    def subscribe_to_all(self, callback: Callable):
        with self._lock:
            if callback not in self._global_subscribers:
                self._global_subscribers.append(callback)
                
    def unsubscribe(self, entity_id: str, callback: Callable):
        with self._lock:
            if callback in self._subscribers[entity_id]:
                self._subscribers[entity_id].remove(callback)
                
    def update_entity_state(self, state: TwinEntityState):
        with self._lock:
            entity = self.scene.get_entity_by_id(state.entity_id)
            if entity:
                entity.update_state(state)
                self._state_updates.append(state.to_dict())
                
                self._notify_subscribers(state)
                
    def _notify_subscribers(self, state: TwinEntityState):
        subscribers = self._subscribers.get(state.entity_id, [])
        global_subs = self._global_subscribers
        
        for callback in subscribers + global_subs:
            try:
                callback(state)
            except Exception as e:
                print(f"[TwinSync] 订阅者回调错误: {e}")
                
    def register_animator(self, entity_id: str, animator: Callable):
        with self._lock:
            self._entity_animators[entity_id] = animator
            
    def unregister_animator(self, entity_id: str):
        with self._lock:
            if entity_id in self._entity_animators:
                del self._entity_animators[entity_id]
                
    def _animation_loop(self):
        while self._is_running:
            try:
                with self._lock:
                    for entity_id, animator in self._entity_animators.items():
                        try:
                            entity = self.scene.get_entity_by_id(entity_id)
                            if entity:
                                new_state = animator(entity)
                                if new_state:
                                    entity.update_state(new_state)
                        except Exception as e:
                            print(f"[TwinSync] 动画错误: {entity_id}: {e}")
                            
                time.sleep(self._sync_interval_seconds)
                
            except Exception as e:
                print(f"[TwinSync] 动画循环错误: {e}")
                time.sleep(0.5)
                
    def start(self):
        if self._is_running:
            return
        self._is_running = True
        self._sync_thread = threading.Thread(
            target=self._animation_loop,
            daemon=True
        )
        self._sync_thread.start()
        
    def stop(self):
        self._is_running = False
        if self._sync_thread:
            self._sync_thread.join(timeout=2.0)
            
    def get_latest_updates(self, limit: int = 100) -> List[Dict]:
        with self._lock:
            return list(self._state_updates)[-limit:]


class TwinUnityAdapter:
    
    def __init__(self, sync_engine: TwinStateSyncEngine):
        self.sync_engine = sync_engine
        self.scene = sync_engine.scene
        
        self._message_handlers: Dict[str, Callable] = {}
        self._outgoing_messages: deque = deque(maxlen=100)
        
        self._is_connected = False
        self._connection_thread: Optional[threading.Thread] = None
        
        self._register_default_handlers()
        
    def _register_default_handlers(self):
        self._message_handlers["ping"] = self._handle_ping
        self._message_handlers["get_scene"] = self._handle_get_scene
        self._message_handlers["get_entity"] = self._handle_get_entity
        self._message_handlers["subscribe_entity"] = self._handle_subscribe_entity
        self._message_handlers["unsubscribe_entity"] = self._handle_unsubscribe_entity
        self._message_handlers["get_updates"] = self._handle_get_updates
        
    def _handle_ping(self, data: Dict) -> Dict:
        return {"type": "pong", "timestamp": datetime.now().isoformat()}
    
    def _handle_get_scene(self, data: Dict) -> Dict:
        return {
            "type": "scene_data",
            "scene": self.scene.to_dict()
        }
    
    def _handle_get_entity(self, data: Dict) -> Dict:
        entity_id = data.get("entity_id")
        entity = self.scene.get_entity_by_id(entity_id)
        if entity:
            return {
                "type": "entity_data",
                "entity": entity.to_dict()
            }
        return {"type": "error", "message": f"Entity not found: {entity_id}"}
    
    def _handle_subscribe_entity(self, data: Dict) -> Dict:
        entity_id = data.get("entity_id")
        
        def callback(state: TwinEntityState):
            msg = {
                "type": "entity_update",
                "entity_id": entity_id,
                "state": state.to_dict()
            }
            self._outgoing_messages.append(msg)
            
        self.sync_engine.subscribe_to_entity(entity_id, callback)
        
        return {"type": "subscribed", "entity_id": entity_id}
    
    def _handle_unsubscribe_entity(self, data: Dict) -> Dict:
        entity_id = data.get("entity_id")
        return {"type": "unsubscribed", "entity_id": entity_id}
    
    def _handle_get_updates(self, data: Dict) -> Dict:
        limit = data.get("limit", 100)
        updates = self.sync_engine.get_latest_updates(limit)
        return {
            "type": "state_updates",
            "updates": updates,
            "count": len(updates)
        }
    
    def process_message(self, message: str) -> str:
        try:
            data = json.loads(message)
            msg_type = data.get("type")
            
            if msg_type in self._message_handlers:
                response = self._message_handlers[msg_type](data)
                return json.dumps(response, ensure_ascii=False)
            else:
                return json.dumps({
                    "type": "error",
                    "message": f"Unknown message type: {msg_type}"
                }, ensure_ascii=False)
                
        except Exception as e:
            return json.dumps({
                "type": "error",
                "message": f"Message processing error: {str(e)}"
            }, ensure_ascii=False)
            
    def get_outgoing_message(self) -> Optional[str]:
        try:
            msg = self._outgoing_messages.popleft()
            return json.dumps(msg, ensure_ascii=False)
        except IndexError:
            return None


class TwinBlenderAdapter:
    
    def __init__(self, sync_engine: TwinStateSyncEngine):
        self.sync_engine = sync_engine
        self.scene = sync_engine.scene
        
        self._export_directory: str = "./twin_export"
        self._last_export: Optional[datetime] = None
        
    def export_to_glb(self, filepath: str) -> bool:
        try:
            scene_data = {
                "asset": {
                    "version": "2.0",
                    "generator": "城市脉搏数字孪生引擎"
                },
                "scene": 0,
                "scenes": [{
                    "name": self.scene.name,
                    "nodes": list(range(len(self.scene.entities)))
                }],
                "nodes": [],
                "meshes": [],
                "materials": []
            }
            
            for entity in self.scene.entities.values():
                node = {
                    "name": entity.name,
                    "mesh": len(scene_data["meshes"]) if entity.mesh else None,
                    "translation": entity.transform.position.to_list(),
                    "rotation": [
                        entity.transform.rotation.x,
                        entity.transform.rotation.y,
                        entity.transform.rotation.z,
                        1.0
                    ],
                    "scale": entity.transform.scale.to_list()
                }
                
                if entity.mesh:
                    mesh_data = {
                        "name": entity.mesh.mesh_id,
                        "primitives": [{
                            "attributes": {
                                "POSITION": 0
                            },
                            "indices": len(scene_data["meshes"]) * 2 if entity.mesh.triangles else None,
                            "material": 0 if entity.material else None
                        }]
                    }
                    scene_data["meshes"].append(mesh_data)
                    
                scene_data["nodes"].append(node)
                
            with open(filepath, 'w', encoding='utf-8') as f:
                json.dump(scene_data, f, ensure_ascii=False, indent=2)
                
            self._last_export = datetime.now()
            return True
            
        except Exception as e:
            print(f"[BlenderAdapter] GLB导出错误: {e}")
            return False
            
    def export_animation_data(self, filepath: str) -> bool:
        try:
            animation_data = {
                "export_time": datetime.now().isoformat(),
                "scene_id": self.scene.scene_id,
                "entities": []
            }
            
            for entity_id, entity in self.scene.entities.items():
                if entity.is_animated:
                    entity_data = {
                        "entity_id": entity_id,
                        "name": entity.name,
                        "state_history": [
                            state.to_dict() for state in entity.state_history
                        ]
                    }
                    animation_data["entities"].append(entity_data)
                    
            with open(filepath, 'w', encoding='utf-8') as f:
                json.dump(animation_data, f, ensure_ascii=False, indent=2)
                
            return True
            
        except Exception as e:
            print(f"[BlenderAdapter] 动画数据导出错误: {e}")
            return False
            
    def get_export_status(self) -> Dict:
        return {
            "last_export": self._last_export.isoformat() if self._last_export else None,
            "export_directory": self._export_directory
        }


class ChangchunDigitalTwin:
    
    def __init__(self, v2x_integration=None, metro_app=None):
        self.v2x_integration = v2x_integration
        self.metro_app = metro_app
        
        self.scene = TwinScene(
            scene_id="changchun_main",
            name="长春数字孪生城市",
            description="长春市智能网联汽车双智试点城市数字孪生体",
            origin_coordinate=GeoCoordinate(43.88, 125.32, 0.0)
        )
        
        self.sync_engine = TwinStateSyncEngine(self.scene)
        self.unity_adapter = TwinUnityAdapter(self.sync_engine)
        self.blender_adapter = TwinBlenderAdapter(self.sync_engine)
        
        self._is_initialized = False
        self._is_running = False
        
    def initialize(self):
        if self._is_initialized:
            return
            
        self._create_default_materials()
        self._create_changchun_entities()
        
        self._is_initialized = True
        
    def _create_default_materials(self):
        materials = [
            TwinMaterial(
                material_id="mat_metro_blue",
                name="地铁蓝",
                color=ColorRGB(0, 161, 233),
                metallic=0.3,
                roughness=0.4
            ),
            TwinMaterial(
                material_id="mat_metro_green",
                name="地铁绿",
                color=ColorRGB(0, 153, 68),
                metallic=0.3,
                roughness=0.4
            ),
            TwinMaterial(
                material_id="mat_metro_red",
                name="地铁红",
                color=ColorRGB(230, 0, 18),
                metallic=0.3,
                roughness=0.4
            ),
            TwinMaterial(
                material_id="mat_road_asphalt",
                name="道路沥青",
                color=ColorRGB(50, 50, 50),
                metallic=0.0,
                roughness=0.9
            ),
            TwinMaterial(
                material_id="mat_building_glass",
                name="建筑玻璃",
                color=ColorRGB(150, 200, 255),
                metallic=0.8,
                roughness=0.1,
                transparent=True,
                opacity=0.6
            ),
            TwinMaterial(
                material_id="mat_autonomous_vehicle",
                name="自动驾驶车辆",
                color=ColorRGB(255, 200, 0),
                metallic=0.7,
                roughness=0.3
            ),
            TwinMaterial(
                material_id="mat_shuttle_stop",
                name="接驳站点",
                color=ColorRGB(0, 200, 100),
                metallic=0.2,
                roughness=0.6
            )
        ]
        
        for mat in materials:
            self.scene.materials[mat.material_id] = mat
            
    def _create_changchun_entities(self):
        station_coords = {
            "一汽总部": GeoCoordinate(43.8543, 125.1987, 10.0),
            "汽车广场": GeoCoordinate(43.8478, 125.2189, 15.0),
            "人民广场": GeoCoordinate(43.8868, 125.3245, 20.0),
            "长春站": GeoCoordinate(43.9012, 125.3356, 25.0),
            "重庆路": GeoCoordinate(43.8823, 125.3289, 15.0)
        }
        
        for name, coord in station_coords.items():
            station_id = f"metro_{name}"
            entity = TwinEntity(
                entity_id=station_id,
                entity_type=TwinEntityType.METRO_STATION,
                name=f"{name}地铁站",
                description=f"长春市 {name} 地铁站",
                layer=TwinLayerType.METRO,
                geo_coordinate=coord,
                transform=TwinTransform(
                    position=coord.to_vector3d(
                        self.scene.origin_coordinate.latitude,
                        self.scene.origin_coordinate.longitude
                    )
                ),
                material=self.scene.materials.get("mat_metro_blue"),
                is_animated=False,
                tags=["metro", "station", "changchun"],
                custom_data={
                    "line": "模拟线路",
                    "is_transfer": True,
                    "platform_count": 4
                }
            )
            entity.current_state = TwinEntityState(
                entity_id=station_id,
                status=TwinEntityStatus.ACTIVE,
                transform=entity.transform,
                custom_properties={
                    "congestion_level": 50.0,
                    "passenger_count": 1000
                }
            )
            self.scene.add_entity(entity)
            
        if self.v2x_integration:
            for shuttle in self.v2x_integration.shuttle_manager.get_all_shuttles():
                shuttle_id = shuttle.vehicle_id
                coord = GeoCoordinate(
                    shuttle.location.latitude,
                    shuttle.location.longitude,
                    2.0
                )
                
                entity = TwinEntity(
                    entity_id=shuttle_id,
                    entity_type=TwinEntityType.AUTONOMOUS_VEHICLE,
                    name=f"自动驾驶接驳车 {shuttle_id}",
                    description=f"一汽厂区自动驾驶接驳车",
                    layer=TwinLayerType.TRAFFIC,
                    geo_coordinate=coord,
                    transform=TwinTransform(
                        position=coord.to_vector3d(
                            self.scene.origin_coordinate.latitude,
                            self.scene.origin_coordinate.longitude
                        )
                    ),
                    material=self.scene.materials.get("mat_autonomous_vehicle"),
                    is_animated=True,
                    animation_speed=1.0,
                    tags=["autonomous", "shuttle", "v2x"],
                    custom_data={
                        "battery_level": shuttle.battery_level,
                        "capacity": shuttle.capacity,
                        "passengers": shuttle.current_passengers,
                        "route_id": shuttle.route_id
                    }
                )
                
                status_map = {
                    "available": TwinEntityStatus.ACTIVE,
                    "en_route": TwinEntityStatus.ACTIVE,
                    "pickup": TwinEntityStatus.ACTIVE,
                    "dropoff": TwinEntityStatus.ACTIVE,
                    "charging": TwinEntityStatus.MAINTENANCE,
                    "maintenance": TwinEntityStatus.MAINTENANCE
                }
                
                entity.current_state = TwinEntityState(
                    entity_id=shuttle_id,
                    status=status_map.get(shuttle.status.value, TwinEntityStatus.INACTIVE),
                    transform=entity.transform,
                    velocity=Vector3D(
                        shuttle.speed_mps * math.cos(math.radians(shuttle.heading_deg)),
                        0.0,
                        shuttle.speed_mps * math.sin(math.radians(shuttle.heading_deg))
                    ),
                    custom_properties={
                        "status": shuttle.status.value,
                        "next_stop": shuttle.next_stop,
                        "eta": shuttle.eta_to_next_stop
                    }
                )
                
                self.scene.add_entity(entity)
                
                def create_animator(vehicle_id):
                    base_angle = random.random() * 360
                    radius = 50 + random.random() * 100
                    angle_speed = 5 + random.random() * 10
                    
                    def animator(entity: TwinEntity) -> Optional[TwinEntityState]:
                        nonlocal base_angle
                        base_angle = (base_angle + angle_speed * 0.01) % 360
                        
                        if not self.v2x_integration:
                            return None
                            
                        shuttle = self.v2x_integration.shuttle_manager._shuttles.get(vehicle_id)
                        if not shuttle:
                            return None
                            
                        coord = GeoCoordinate(
                            shuttle.location.latitude,
                            shuttle.location.longitude,
                            2.0
                        )
                        
                        new_transform = TwinTransform(
                            position=coord.to_vector3d(
                                self.scene.origin_coordinate.latitude,
                                self.scene.origin_coordinate.longitude
                            ),
                            rotation=Vector3D(0, shuttle.heading_deg, 0)
                        )
                        
                        status_map = {
                            "available": TwinEntityStatus.ACTIVE,
                            "en_route": TwinEntityStatus.ACTIVE,
                            "pickup": TwinEntityStatus.ACTIVE,
                            "dropoff": TwinEntityStatus.ACTIVE,
                            "charging": TwinEntityStatus.MAINTENANCE,
                            "maintenance": TwinEntityStatus.MAINTENANCE
                        }
                        
                        return TwinEntityState(
                            entity_id=vehicle_id,
                            status=status_map.get(shuttle.status.value, TwinEntityStatus.INACTIVE),
                            transform=new_transform,
                            velocity=Vector3D(
                                shuttle.speed_mps * math.cos(math.radians(shuttle.heading_deg)),
                                0.0,
                                shuttle.speed_mps * math.sin(math.radians(shuttle.heading_deg))
                            ),
                            custom_properties={
                                "battery_level": shuttle.battery_level,
                                "passengers": shuttle.current_passengers,
                                "next_stop": shuttle.next_stop
                            }
                        )
                        
                    return animator
                    
                self.sync_engine.register_animator(shuttle_id, create_animator(shuttle_id))
                
    def start(self):
        if not self._is_initialized:
            self.initialize()
            
        if self._is_running:
            return
            
        self._is_running = True
        self.sync_engine.start()
        
    def stop(self):
        self._is_running = False
        self.sync_engine.stop()
        
    def get_scene_info(self) -> Dict:
        return {
            "scene_id": self.scene.scene_id,
            "name": self.scene.name,
            "description": self.scene.description,
            "entity_count": len(self.scene.entities),
            "material_count": len(self.scene.materials),
            "is_running": self._is_running,
            "sync_engine_stats": {
                "update_count": len(self.sync_engine.get_latest_updates(1000))
            }
        }
        
    def get_entities_by_type(self, entity_type: str) -> List[Dict]:
        try:
            entity_type_enum = TwinEntityType(entity_type)
            entities = self.scene.get_entities_by_type(entity_type_enum)
            return [e.to_dict() for e in entities]
        except ValueError:
            return []
        
    def update_metro_station_congestion(self, station_name: str, congestion: float):
        for entity_id, entity in self.scene.entities.items():
            if entity.entity_type == TwinEntityType.METRO_STATION:
                if station_name in entity.name or entity.name in station_name:
                    new_state = TwinEntityState(
                        entity_id=entity_id,
                        status=TwinEntityStatus.ALERT if congestion > 70 else TwinEntityStatus.ACTIVE,
                        transform=entity.transform,
                        custom_properties={
                            "congestion_level": congestion,
                            "timestamp": datetime.now().isoformat()
                        }
                    )
                    self.sync_engine.update_entity_state(new_state)
                    return True
        return False
        
    def process_unity_message(self, message: str) -> str:
        return self.unity_adapter.process_message(message)
        
    def export_to_glb(self, filepath: str) -> bool:
        return self.blender_adapter.export_to_glb(filepath)
        
    def export_animation_data(self, filepath: str) -> bool:
        return self.blender_adapter.export_animation_data(filepath)


class ImmersiveExperienceManager:
    
    def __init__(self, digital_twin: ChangchunDigitalTwin):
        self.digital_twin = digital_twin
        
        self._viewpoints: Dict[str, Dict] = {}
        self._tours: Dict[str, List[str]] = {}
        self._active_tour: Optional[str] = None
        self._tour_step: int = 0
        
        self._user_position: Vector3D = Vector3D(0, 50, 0)
        self._user_rotation: Vector3D = Vector3D(0, 0, 0)
        self._user_fov: float = 60.0
        
        self._init_presets()
        
    def _init_presets(self):
        self._viewpoints = {
            "people_square": {
                "name": "人民广场鸟瞰",
                "position": Vector3D(0, 500, 0).to_list(),
                "rotation": Vector3D(-45, 0, 0).to_list(),
                "fov": 60.0,
                "description": "长春市中心人民广场全景"
            },
            "faw_headquarters": {
                "name": "一汽总部",
                "position": Vector3D(-2000, 200, -1000).to_list(),
                "rotation": Vector3D(-30, 45, 0).to_list(),
                "fov": 60.0,
                "description": "一汽集团总部区域"
            },
            "metro_station_ground": {
                "name": "地铁站地面",
                "position": Vector3D(0, 5, 0).to_list(),
                "rotation": Vector3D(0, 0, 0).to_list(),
                "fov": 90.0,
                "description": "地铁站地面视角"
            }
        }
        
        self._tours = {
            "city_overview": [
                "people_square",
                "faw_headquarters",
                "metro_station_ground"
            ],
            "commute_route": [
                "faw_headquarters",
                "metro_station_ground",
                "people_square"
            ]
        }
        
    def get_viewpoint(self, viewpoint_id: str) -> Optional[Dict]:
        return self._viewpoints.get(viewpoint_id)
        
    def get_all_viewpoints(self) -> Dict[str, Dict]:
        return dict(self._viewpoints)
        
    def start_tour(self, tour_id: str) -> bool:
        if tour_id not in self._tours:
            return False
        self._active_tour = tour_id
        self._tour_step = 0
        return True
        
    def get_current_tour_step(self) -> Optional[Dict]:
        if not self._active_tour:
            return None
        tour = self._tours[self._active_tour]
        if self._tour_step >= len(tour):
            return None
        viewpoint_id = tour[self._tour_step]
        viewpoint = self._viewpoints.get(viewpoint_id)
        if viewpoint:
            return {
                "tour_id": self._active_tour,
                "step": self._tour_step,
                "total_steps": len(tour),
                "viewpoint": viewpoint
            }
        return None
        
    def next_tour_step(self) -> bool:
        if not self._active_tour:
            return False
        tour = self._tours[self._active_tour]
        if self._tour_step < len(tour) - 1:
            self._tour_step += 1
            return True
        return False
        
    def prev_tour_step(self) -> bool:
        if not self._active_tour:
            return False
        if self._tour_step > 0:
            self._tour_step -= 1
            return True
        return False
        
    def end_tour(self):
        self._active_tour = None
        self._tour_step = 0
        
    def get_user_camera(self) -> Dict:
        return {
            "position": self._user_position.to_list(),
            "rotation": self._user_rotation.to_list(),
            "fov": self._user_fov
        }
        
    def set_user_camera(self, position: List[float], rotation: List[float], fov: float = 60.0):
        self._user_position = Vector3D(*position)
        self._user_rotation = Vector3D(*rotation)
        self._user_fov = fov
        
    def fly_to_viewpoint(self, viewpoint_id: str) -> Dict:
        viewpoint = self._viewpoints.get(viewpoint_id)
        if viewpoint:
            self.set_user_camera(
                viewpoint["position"],
                viewpoint["rotation"],
                viewpoint.get("fov", 60.0)
            )
            return {"success": True, "viewpoint": viewpoint}
        return {"success": False, "reason": "viewpoint_not_found"}
        
    def get_nearby_entities(self, radius_meters: float = 100.0) -> List[Dict]:
        nearby = []
        for entity in self.digital_twin.scene.entities.values():
            distance = self._user_position.distance_to(entity.transform.position)
            if distance <= radius_meters:
                entity_dict = entity.to_dict()
                entity_dict["distance_meters"] = round(distance, 2)
                nearby.append(entity_dict)
                
        nearby.sort(key=lambda x: x["distance_meters"])
        return nearby
        
    def highlight_entity(self, entity_id: str) -> bool:
        entity = self.digital_twin.scene.get_entity_by_id(entity_id)
        if entity and entity.material:
            if "highlighted" not in entity.tags:
                entity.tags.append("highlighted")
                return True
        return False
        
    def clear_highlight(self, entity_id: str) -> bool:
        entity = self.digital_twin.scene.get_entity_by_id(entity_id)
        if entity:
            if "highlighted" in entity.tags:
                entity.tags.remove("highlighted")
                return True
        return False
        
    def get_immersive_stats(self) -> Dict:
        return {
            "viewpoints_count": len(self._viewpoints),
            "tours_count": len(self._tours),
            "active_tour": self._active_tour,
            "current_tour_step": self._tour_step,
            "user_camera": self.get_user_camera()
        }
