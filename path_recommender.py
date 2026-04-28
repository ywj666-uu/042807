import networkx as nx
import pandas as pd
import numpy as np
from typing import Dict, List, Tuple, Optional
from dataclasses import dataclass
from datetime import datetime, timedelta
import os


@dataclass
class PathResult:
    path: List[str]
    total_distance: float
    total_time: float
    total_congestion: float
    transfers_count: int
    comfort_score: float
    path_details: List[Dict]
    
    def to_dict(self) -> Dict:
        return {
            "path": self.path,
            "stations_count": len(self.path),
            "total_distance_km": round(self.total_distance, 2),
            "total_time_min": round(self.total_time, 1),
            "avg_congestion": round(self.total_congestion / max(len(self.path), 1), 1),
            "transfers_count": self.transfers_count,
            "comfort_score": round(self.comfort_score, 2),
            "path_details": self.path_details
        }


class PathRecommender:
    def __init__(self, data_dir="./data"):
        self.data_dir = data_dir
        self.G = nx.DiGraph()
        self.stations_df = None
        self.connections_df = None
        self.congestion_df = None
        self.convenience_df = None
        self.station_congestion = {}
        
        self.dynamic_weights: Dict[str, Dict[str, float]] = {}
        self.weight_injection_timestamp: Optional[datetime] = None
        self.monitored_route: Optional[Dict] = None
        
        self._load_data()
        self._build_weighted_graph()
    
    def _load_data(self):
        data_files = {
            "stations": "stations.csv",
            "connections": "connections.csv",
            "congestion": "congestion.csv",
            "convenience": "convenience.csv"
        }
        
        for attr, filename in data_files.items():
            filepath = os.path.join(self.data_dir, filename)
            if os.path.exists(filepath):
                df = pd.read_csv(filepath, encoding="utf-8-sig")
                setattr(self, f"{attr}_df", df)
        
        if self.congestion_df is not None:
            self._preprocess_congestion()
    
    def _preprocess_congestion(self):
        for period in ["早高峰", "平峰", "晚高峰", "夜间"]:
            period_data = self.congestion_df[self.congestion_df["time_period"] == period]
            self.station_congestion[period] = dict(
                zip(period_data["station_name"], period_data["congestion_index"])
            )
    
    def _get_station_congestion(self, station: str, period: str = "平峰") -> float:
        if period in self.dynamic_weights and station in self.dynamic_weights[period]:
            return self.dynamic_weights[period][station]
        
        return self.station_congestion.get(period, {}).get(station, 50.0)
    
    def _build_weighted_graph(self):
        if self.stations_df is None or self.connections_df is None:
            return
        
        for _, station in self.stations_df.iterrows():
            station_name = station["station_name"]
            self.G.add_node(
                station_name,
                lines=station.get("lines", ""),
                is_transfer=station.get("is_transfer", False),
                importance=station.get("importance", 5)
            )
        
        regular_connections = self.connections_df[
            ~self.connections_df.get("is_transfer", pd.Series([False] * len(self.connections_df)))
        ]
        
        for _, conn in regular_connections.iterrows():
            station_from = conn["station_from"]
            station_to = conn["station_to"]
            
            if station_from == station_to:
                continue
            
            distance = conn.get("distance_km", 2.0)
            travel_time = conn.get("base_travel_time_min", 3)
            
            self.G.add_edge(
                station_from, station_to,
                distance=distance,
                travel_time=travel_time,
                line=conn.get("line", ""),
                color=conn.get("line_color", "#808080")
            )
        
        self._add_transfer_edges()
        
        print(f"路径推荐图构建完成: {self.G.number_of_nodes()} 个站点, {self.G.number_of_edges()} 条边")
    
    def _add_transfer_edges(self):
        if self.stations_df is None:
            return
        
        transfer_stations = self.stations_df[self.stations_df["is_transfer"]]
        
        for _, station in transfer_stations.iterrows():
            station_name = station["station_name"]
            lines = str(station.get("lines", "")).split(",")
            
            if len(lines) < 2:
                continue
            
            for i in range(len(lines)):
                for j in range(i + 1, len(lines)):
                    line1 = lines[i].strip()
                    line2 = lines[j].strip()
                    
                    transfer_time = self._get_transfer_time(station_name)
                    
                    self.G.add_edge(
                        station_name, station_name,
                        distance=0.0,
                        travel_time=transfer_time,
                        is_transfer=True,
                        from_line=line1,
                        to_line=line2
                    )
    
    def _get_transfer_time(self, station: str) -> float:
        if self.convenience_df is not None:
            station_data = self.convenience_df[self.convenience_df["station_name"] == station]
            if not station_data.empty:
                avg_time = station_data.iloc[0].get("avg_transfer_time_min", 5.0)
                return float(avg_time)
        return 5.0
    
    def _calculate_comfort_weight(self, station: str, next_station: str, 
                                   edge_data: Dict, period: str = "平峰") -> float:
        distance = edge_data.get("distance", 2.0)
        travel_time = edge_data.get("travel_time", 3)
        is_transfer = edge_data.get("is_transfer", False)
        
        station_congestion = self._get_station_congestion(station, period)
        next_congestion = self._get_station_congestion(next_station, period)
        avg_congestion = (station_congestion + next_congestion) / 2
        
        congestion_factor = 1.0 + (avg_congestion / 100.0) * 2.0
        
        transfer_penalty = 0
        if is_transfer:
            transfer_penalty = 10.0
        
        time_weight = travel_time * congestion_factor
        distance_weight = distance * 0.5
        
        return time_weight + distance_weight + transfer_penalty
    
    def _build_comfort_graph(self, period: str = "平峰") -> nx.DiGraph:
        comfort_G = nx.DiGraph()
        
        for node in self.G.nodes():
            comfort_G.add_node(node, **self.G.nodes[node])
        
        for u, v, data in self.G.edges(data=True):
            comfort_weight = self._calculate_comfort_weight(u, v, data, period)
            comfort_G.add_edge(u, v, **data, comfort_weight=comfort_weight)
        
        return comfort_G
    
    def find_shortest_path(self, station_from: str, station_to: str) -> Optional[PathResult]:
        return self._find_path(station_from, station_to, weight="distance")
    
    def find_fastest_path(self, station_from: str, station_to: str) -> Optional[PathResult]:
        return self._find_path(station_from, station_to, weight="travel_time")
    
    def find_most_comfortable_path(self, station_from: str, station_to: str, 
                                    period: str = "平峰") -> Optional[PathResult]:
        comfort_G = self._build_comfort_graph(period)
        
        if station_from not in comfort_G.nodes():
            return None
        if station_to not in comfort_G.nodes():
            return None
        
        try:
            path = nx.shortest_path(comfort_G, station_from, station_to, weight="comfort_weight")
            return self._calculate_path_metrics(path, comfort_G, period)
        except (nx.NetworkXNoPath, nx.NodeNotFound):
            return None
    
    def _find_path(self, station_from: str, station_to: str, weight: str) -> Optional[PathResult]:
        if station_from not in self.G.nodes():
            return None
        if station_to not in self.G.nodes():
            return None
        
        try:
            path = nx.shortest_path(self.G, station_from, station_to, weight=weight)
            return self._calculate_path_metrics(path, self.G)
        except (nx.NetworkXNoPath, nx.NodeNotFound):
            return None
    
    def _calculate_path_metrics(self, path: List[str], graph: nx.DiGraph, 
                                 period: str = "平峰") -> PathResult:
        total_distance = 0.0
        total_time = 0.0
        total_congestion = 0.0
        transfers_count = 0
        path_details = []
        current_line = None
        
        simplified_path = []
        for station in path:
            if not simplified_path or simplified_path[-1] != station:
                simplified_path.append(station)
        
        path = simplified_path
        
        for i in range(len(path) - 1):
            station_from = path[i]
            station_to = path[i + 1]
            
            if not graph.has_edge(station_from, station_to):
                continue
            
            edge_data = graph[station_from][station_to]
            
            is_transfer_edge = edge_data.get("is_transfer", False)
            
            if is_transfer_edge:
                transfers_count += 1
                from_line = edge_data.get("from_line", "")
                to_line = edge_data.get("to_line", "")
                
                path_details.append({
                    "type": "transfer",
                    "station": station_from,
                    "from_line": from_line,
                    "to_line": to_line,
                    "transfer_time": edge_data.get("travel_time", 5.0)
                })
                
                total_time += edge_data.get("travel_time", 5.0)
            else:
                line = edge_data.get("line", "")
                
                if current_line and current_line != line and not is_transfer_edge:
                    transfers_count += 1
                
                current_line = line
                
                distance = edge_data.get("distance", 0.0)
                travel_time = edge_data.get("travel_time", 0.0)
                
                total_distance += distance
                total_time += travel_time
                
                path_details.append({
                    "type": "travel",
                    "from": station_from,
                    "to": station_to,
                    "line": line,
                    "distance": distance,
                    "travel_time": travel_time
                })
            
            station_congestion = self._get_station_congestion(station_from, period)
            total_congestion += station_congestion
        
        if path:
            last_station_congestion = self._get_station_congestion(path[-1], period)
            total_congestion += last_station_congestion
        
        avg_congestion = total_congestion / len(path) if path else 0
        comfort_score = 10.0 - (avg_congestion / 100.0) * 5.0 - (transfers_count * 0.5)
        comfort_score = max(1.0, min(10.0, comfort_score))
        
        return PathResult(
            path=path,
            total_distance=total_distance,
            total_time=total_time,
            total_congestion=total_congestion,
            transfers_count=transfers_count,
            comfort_score=comfort_score,
            path_details=path_details
        )
    
    def recommend_paths(self, station_from: str, station_to: str, 
                        period: str = "平峰") -> Dict:
        if station_from not in self.G.nodes():
            return {"error": f"起点站 {station_from} 不存在"}
        if station_to not in self.G.nodes():
            return {"error": f"终点站 {station_to} 不存在"}
        
        recommendations = {
            "station_from": station_from,
            "station_to": station_to,
            "time_period": period,
            "recommendations": []
        }
        
        shortest_path = self.find_shortest_path(station_from, station_to)
        if shortest_path:
            recommendations["recommendations"].append({
                "type": "shortest",
                "label": "距离最短",
                "description": "选择总距离最短的路线",
                "result": shortest_path.to_dict()
            })
        
        fastest_path = self.find_fastest_path(station_from, station_to)
        if fastest_path:
            recommendations["recommendations"].append({
                "type": "fastest",
                "label": "时间最快",
                "description": "选择总耗时最少的路线",
                "result": fastest_path.to_dict()
            })
        
        comfortable_path = self.find_most_comfortable_path(station_from, station_to, period)
        if comfortable_path:
            recommendations["recommendations"].append({
                "type": "comfortable",
                "label": "最舒适",
                "description": "综合考虑拥挤度、换乘次数，选择最舒适的通勤路线",
                "result": comfortable_path.to_dict()
            })
        
        recommendations["recommendations"].sort(
            key=lambda x: x["result"]["comfort_score"], 
            reverse=True
        )
        
        return recommendations
    
    def compare_paths(self, station_from: str, station_to: str, 
                      period: str = "平峰") -> pd.DataFrame:
        recommendations = self.recommend_paths(station_from, station_to, period)
        
        if "error" in recommendations:
            return pd.DataFrame()
        
        comparison_data = []
        for rec in recommendations["recommendations"]:
            result = rec["result"]
            comparison_data.append({
                "路线类型": rec["label"],
                "站点数": result["stations_count"],
                "总距离(km)": result["total_distance_km"],
                "预计时间(分钟)": result["total_time_min"],
                "换乘次数": result["transfers_count"],
                "平均拥挤度": result["avg_congestion"],
                "舒适度评分": result["comfort_score"]
            })
        
        return pd.DataFrame(comparison_data)
    
    def get_all_stations(self) -> List[str]:
        return list(self.G.nodes())
    
    def get_station_lines(self, station: str) -> List[str]:
        if station not in self.G.nodes():
            return []
        
        lines_str = self.G.nodes[station].get("lines", "")
        return [line.strip() for line in lines_str.split(",") if line.strip()]
    
    def is_transfer_station(self, station: str) -> bool:
        if station not in self.G.nodes():
            return False
        return self.G.nodes[station].get("is_transfer", False)
    
    def inject_prediction_weights(self, prediction_data: Dict[str, float], 
                                   period: str = "平峰",
                                   merge_strategy: str = "replace") -> Dict:
        if period not in self.dynamic_weights:
            self.dynamic_weights[period] = {}
        
        stats = {
            "period": period,
            "stations_updated": 0,
            "stations_added": 0,
            "merge_strategy": merge_strategy
        }
        
        for station, predicted_congestion in prediction_data.items():
            if station not in self.G.nodes():
                continue
            
            clamped_value = max(0.0, min(100.0, float(predicted_congestion)))
            
            if merge_strategy == "replace":
                self.dynamic_weights[period][station] = clamped_value
                if station not in self.station_congestion.get(period, {}):
                    stats["stations_added"] += 1
                else:
                    stats["stations_updated"] += 1
                    
            elif merge_strategy == "average":
                base_value = self._get_station_congestion(station, period)
                self.dynamic_weights[period][station] = (base_value + clamped_value) / 2.0
                stats["stations_updated"] += 1
                
            elif merge_strategy == "prediction_bias":
                base_value = self._get_station_congestion(station, period)
                self.dynamic_weights[period][station] = base_value * 0.3 + clamped_value * 0.7
                stats["stations_updated"] += 1
        
        self.weight_injection_timestamp = datetime.now()
        
        return stats
    
    def inject_node_weights_to_graph(self, period: str = "平峰") -> int:
        updated_count = 0
        
        for node in self.G.nodes():
            congestion = self._get_station_congestion(node, period)
            
            if congestion >= 80:
                weight_factor = 3.0
            elif congestion >= 60:
                weight_factor = 2.0
            elif congestion >= 40:
                weight_factor = 1.5
            else:
                weight_factor = 1.0
            
            current_attrs = dict(self.G.nodes[node])
            current_attrs.update({
                "dynamic_congestion": congestion,
                "weight_factor": weight_factor,
                "last_updated": datetime.now().isoformat()
            })
            self.G.nodes[node].update(current_attrs)
            updated_count += 1
        
        for u, v, data in self.G.edges(data=True):
            if not data.get("is_transfer", False):
                u_congestion = self._get_station_congestion(u, period)
                v_congestion = self._get_station_congestion(v, period)
                avg_congestion = (u_congestion + v_congestion) / 2.0
                
                base_time = data.get("travel_time", 3.0)
                base_distance = data.get("distance", 2.0)
                
                congestion_factor = 1.0 + (avg_congestion / 100.0) * 2.0
                
                adjusted_time = base_time * congestion_factor
                
                data["dynamic_congestion_factor"] = congestion_factor
                data["adjusted_travel_time"] = adjusted_time
                data["last_weight_update"] = datetime.now().isoformat()
        
        return updated_count
    
    def clear_dynamic_weights(self, period: str = None) -> int:
        cleared_count = 0
        
        if period:
            if period in self.dynamic_weights:
                cleared_count = len(self.dynamic_weights[period])
                del self.dynamic_weights[period]
        else:
            for period_weights in self.dynamic_weights.values():
                cleared_count += len(period_weights)
            self.dynamic_weights.clear()
        
        self.weight_injection_timestamp = None
        
        return cleared_count
    
    def get_current_weights(self, period: str = "平峰") -> Dict[str, float]:
        if period in self.dynamic_weights:
            return dict(self.dynamic_weights[period])
        
        base_weights = self.station_congestion.get(period, {})
        return {k: v for k, v in base_weights.items()}
    
    def get_weight_injection_info(self) -> Dict:
        return {
            "is_injected": len(self.dynamic_weights) > 0,
            "injection_timestamp": self.weight_injection_timestamp.isoformat() if self.weight_injection_timestamp else None,
            "periods_with_injected_weights": list(self.dynamic_weights.keys()),
            "total_injected_stations": sum(len(v) for v in self.dynamic_weights.values())
        }
    
    def set_monitored_route(self, start: str, end: str, path: List[str], period: str = "平峰"):
        self.monitored_route = {
            "start": start,
            "end": end,
            "path": path,
            "period": period,
            "set_at": datetime.now(),
            "last_recalculated": None
        }
    
    def get_monitored_route(self) -> Optional[Dict]:
        return self.monitored_route
    
    def clear_monitored_route(self):
        self.monitored_route = None
    
    def force_recalculate_monitored_route(self, 
                                          reason: str = "动态权重更新",
                                          notify_callback: Callable = None) -> Optional[Dict]:
        if not self.monitored_route:
            return None
        
        start = self.monitored_route["start"]
        end = self.monitored_route["end"]
        period = self.monitored_route["period"]
        old_path = self.monitored_route["path"]
        
        recommendations = self.recommend_paths(start, end, period)
        
        if "error" in recommendations or not recommendations["recommendations"]:
            return None
        
        best_rec = recommendations["recommendations"][0]
        new_path = best_rec["result"]["path"]
        
        path_changed = old_path != new_path
        
        result = {
            "old_path": old_path,
            "new_path": new_path,
            "path_changed": path_changed,
            "reason": reason,
            "new_recommendation": best_rec,
            "recalculated_at": datetime.now()
        }
        
        if path_changed:
            self.monitored_route["path"] = new_path
            self.monitored_route["last_recalculated"] = datetime.now()
            
            if notify_callback:
                try:
                    notify_callback(result)
                except Exception as e:
                    print(f"[PathRecommender] 通知回调错误: {e}")
        
        return result
    
    def check_route_risk_and_recalculate(self, 
                                           risk_threshold: float = 75.0,
                                           period: str = "平峰",
                                           notify_callback: Callable = None) -> Optional[Dict]:
        if not self.monitored_route:
            return None
        
        path = self.monitored_route["path"]
        risky_stations = []
        
        for station in path:
            congestion = self._get_station_congestion(station, period)
            if congestion >= risk_threshold:
                risky_stations.append({
                    "station": station,
                    "congestion": congestion
                })
        
        if not risky_stations:
            return None
        
        reason = f"检测到高风险站点: {', '.join([s['station'] for s in risky_stations])}"
        
        return self.force_recalculate_monitored_route(
            reason=reason,
            notify_callback=notify_callback
        )


if __name__ == "__main__":
    recommender = PathRecommender()
    
    print("\n" + "="*60)
    print("城市脉搏 - 智能路径推荐系统")
    print("="*60)
    
    test_routes = [
        ("西直门", "国贸", "早高峰"),
        ("中关村", "朝阳门", "晚高峰"),
        ("北京南站", "望京西", "平峰")
    ]
    
    for station_from, station_to, period in test_routes:
        print(f"\n{'-'*60}")
        print(f"路径查询: {station_from} -> {station_to} ({period})")
        print(f"{'-'*60}")
        
        comparison = recommender.compare_paths(station_from, station_to, period)
        
        if not comparison.empty:
            print("\n路线对比:")
            print(comparison.to_string(index=False))
            
            recommendations = recommender.recommend_paths(station_from, station_to, period)
            
            if "error" not in recommendations:
                best = recommendations["recommendations"][0]
                print(f"\n推荐路线: {best['label']}")
                print(f"路线详情: {' -> '.join(best['result']['path'])}")
                print(f"舒适度评分: {best['result']['comfort_score']}/10")
    
    print("\n" + "="*60)
    print("路径推荐系统测试完成")
    print("="*60)
