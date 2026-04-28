import networkx as nx
import pandas as pd
import numpy as np
from typing import Dict, List, Tuple, Optional
import os


class MetroNetworkAnalyzer:
    def __init__(self, data_dir="./data"):
        self.data_dir = data_dir
        self.G = nx.Graph()
        self.stations_df = None
        self.connections_df = None
        self.congestion_df = None
        self.convenience_df = None
        self._load_data()
        self._build_graph()
    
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
    
    def _build_graph(self):
        if self.stations_df is None or self.connections_df is None:
            return
        
        for _, station in self.stations_df.iterrows():
            station_name = station["station_name"]
            self.G.add_node(
                station_name,
                lines=station.get("lines", ""),
                is_transfer=station.get("is_transfer", False),
                importance=station.get("importance", 5),
                x=station.get("x", np.random.uniform(0, 100)),
                y=station.get("y", np.random.uniform(0, 100))
            )
        
        for _, conn in self.connections_df.iterrows():
            station_from = conn["station_from"]
            station_to = conn["station_to"]
            
            if station_from == station_to:
                continue
            
            edge_attrs = {
                "line": conn.get("line", ""),
                "distance": conn.get("distance_km", 2.0),
                "travel_time": conn.get("base_travel_time_min", 3),
                "color": conn.get("line_color", "#808080")
            }
            
            if not self.G.has_edge(station_from, station_to):
                self.G.add_edge(station_from, station_to, **edge_attrs)
        
        print(f"地铁网络构建完成: {self.G.number_of_nodes()} 个站点, {self.G.number_of_edges()} 条连接")
    
    def get_network_stats(self) -> Dict:
        if self.G.number_of_nodes() == 0:
            return {"error": "网络未构建"}
        
        stats = {
            "total_nodes": self.G.number_of_nodes(),
            "total_edges": self.G.number_of_edges(),
            "is_connected": nx.is_connected(self.G),
            "average_degree": round(sum(dict(self.G.degree()).values()) / self.G.number_of_nodes(), 2),
            "density": round(nx.density(self.G), 4),
            "number_connected_components": nx.number_connected_components(self.G)
        }
        
        if stats["is_connected"]:
            try:
                stats["diameter"] = nx.diameter(self.G)
                stats["average_shortest_path_length"] = round(nx.average_shortest_path_length(self.G), 2)
            except:
                pass
        
        return stats
    
    def find_key_stations(self, top_n: int = 10) -> pd.DataFrame:
        if self.G.number_of_nodes() == 0:
            return pd.DataFrame()
        
        centrality_measures = {
            "degree_centrality": nx.degree_centrality(self.G),
            "betweenness_centrality": nx.betweenness_centrality(self.G, k=min(100, self.G.number_of_nodes())),
            "closeness_centrality": nx.closeness_centrality(self.G)
        }
        
        stations_data = []
        for station in self.G.nodes():
            station_info = {
                "station_name": station,
                "degree_centrality": round(centrality_measures["degree_centrality"].get(station, 0), 4),
                "betweenness_centrality": round(centrality_measures["betweenness_centrality"].get(station, 0), 4),
                "closeness_centrality": round(centrality_measures["closeness_centrality"].get(station, 0), 4),
                "degree": self.G.degree(station)
            }
            
            node_data = self.G.nodes[station]
            station_info["is_transfer"] = node_data.get("is_transfer", False)
            station_info["importance"] = node_data.get("importance", 5)
            
            stations_data.append(station_info)
        
        df = pd.DataFrame(stations_data)
        df["combined_score"] = (
            df["degree_centrality"] * 0.3 +
            df["betweenness_centrality"] * 0.4 +
            df["closeness_centrality"] * 0.3
        )
        
        df = df.sort_values("combined_score", ascending=False)
        return df.head(top_n)
    
    def analyze_connectivity(self) -> Dict:
        if self.G.number_of_nodes() == 0:
            return {"error": "网络未构建"}
        
        analysis = {}
        
        articulation_points = list(nx.articulation_points(self.G))
        analysis["articulation_points_count"] = len(articulation_points)
        analysis["articulation_points"] = articulation_points[:20] if len(articulation_points) > 20 else articulation_points
        
        if len(articulation_points) > 0:
            ap_data = []
            for ap in articulation_points:
                ap_data.append({
                    "station": ap,
                    "degree": self.G.degree(ap),
                    "is_transfer": self.G.nodes[ap].get("is_transfer", False)
                })
            analysis["articulation_points_details"] = ap_data
        
        bridges = list(nx.bridges(self.G))
        analysis["bridges_count"] = len(bridges)
        analysis["bridges_sample"] = bridges[:10] if len(bridges) > 10 else bridges
        
        node_connectivity = nx.node_connectivity(self.G)
        edge_connectivity = nx.edge_connectivity(self.G)
        analysis["node_connectivity"] = node_connectivity
        analysis["edge_connectivity"] = edge_connectivity
        
        return analysis
    
    def find_shortest_path(self, station_from: str, station_to: str, weight: str = "distance") -> Dict:
        if self.G.number_of_nodes() == 0:
            return {"error": "网络未构建"}
        
        if station_from not in self.G.nodes():
            return {"error": f"起点站 {station_from} 不存在"}
        if station_to not in self.G.nodes():
            return {"error": f"终点站 {station_to} 不存在"}
        
        try:
            if weight and weight in ["distance", "travel_time"]:
                path = nx.shortest_path(self.G, station_from, station_to, weight=weight)
                length = nx.shortest_path_length(self.G, station_from, station_to, weight=weight)
            else:
                path = nx.shortest_path(self.G, station_from, station_to)
                length = len(path) - 1
            
            path_details = self._get_path_details(path)
            
            return {
                "success": True,
                "path": path,
                "stations_count": len(path),
                f"total_{weight}": round(length, 2) if weight else length,
                "path_details": path_details
            }
        except nx.NetworkXNoPath:
            return {"error": f"无法找到从 {station_from} 到 {station_to} 的路径"}
    
    def _get_path_details(self, path: List[str]) -> List[Dict]:
        details = []
        for i in range(len(path) - 1):
            station_from = path[i]
            station_to = path[i + 1]
            
            if self.G.has_edge(station_from, station_to):
                edge_data = self.G[station_from][station_to]
                details.append({
                    "from": station_from,
                    "to": station_to,
                    "line": edge_data.get("line", "未知线路"),
                    "distance": edge_data.get("distance", 0),
                    "travel_time": edge_data.get("travel_time", 0)
                })
        
        return details
    
    def find_all_paths(self, station_from: str, station_to: str, max_paths: int = 5) -> List[Dict]:
        if self.G.number_of_nodes() == 0:
            return []
        
        if station_from not in self.G.nodes() or station_to not in self.G.nodes():
            return []
        
        paths = []
        try:
            all_paths_generator = nx.all_simple_paths(
                self.G, station_from, station_to, 
                cutoff=min(15, self.G.number_of_nodes())
            )
            
            for i, path in enumerate(all_paths_generator):
                if i >= max_paths:
                    break
                
                total_distance = 0
                total_time = 0
                for j in range(len(path) - 1):
                    if self.G.has_edge(path[j], path[j + 1]):
                        edge_data = self.G[path[j]][path[j + 1]]
                        total_distance += edge_data.get("distance", 0)
                        total_time += edge_data.get("travel_time", 0)
                
                paths.append({
                    "path": path,
                    "stations_count": len(path),
                    "total_distance": round(total_distance, 2),
                    "total_time": round(total_time, 2)
                })
            
            paths.sort(key=lambda x: x["total_distance"])
            
        except:
            pass
        
        return paths
    
    def analyze_line_connectivity(self) -> Dict:
        if self.stations_df is None:
            return {"error": "站点数据未加载"}
        
        line_analysis = {}
        
        lines = set()
        for _, station in self.stations_df.iterrows():
            station_lines = str(station.get("lines", "")).split(",")
            for line in station_lines:
                if line.strip():
                    lines.add(line.strip())
        
        for line in sorted(lines):
            line_stations = self.stations_df[
                self.stations_df["lines"].str.contains(line, na=False)
            ]["station_name"].tolist()
            
            if len(line_stations) < 2:
                continue
            
            line_subgraph = self.G.subgraph(line_stations)
            
            line_analysis[line] = {
                "stations_count": len(line_stations),
                "connections_count": line_subgraph.number_of_edges(),
                "is_connected": nx.is_connected(line_subgraph) if line_subgraph.number_of_nodes() > 0 else False,
                "transfer_stations": [s for s in line_stations if self.G.nodes[s].get("is_transfer", False)]
            }
        
        return line_analysis
    
    def generate_network_report(self) -> Dict:
        report = {}
        
        network_stats = self.get_network_stats()
        report["network_statistics"] = network_stats
        
        key_stations = self.find_key_stations(15)
        if not key_stations.empty:
            report["key_stations_top15"] = key_stations.to_dict("records")
        
        connectivity_analysis = self.analyze_connectivity()
        report["connectivity_analysis"] = connectivity_analysis
        
        line_analysis = self.analyze_line_connectivity()
        report["line_analysis"] = line_analysis
        
        return report
    
    def save_network_analysis(self, output_dir="./network_results"):
        import os
        import json
        os.makedirs(output_dir, exist_ok=True)
        
        report = self.generate_network_report()
        with open(f"{output_dir}/network_report.json", "w", encoding="utf-8") as f:
            json.dump(report, f, ensure_ascii=False, indent=2)
        
        key_stations = self.find_key_stations(20)
        if not key_stations.empty:
            key_stations.to_csv(f"{output_dir}/key_stations.csv", index=False, encoding="utf-8-sig")
        
        print(f"网络分析结果已保存到: {output_dir}")
        return report


if __name__ == "__main__":
    network_analyzer = MetroNetworkAnalyzer()
    
    print("\n" + "="*50)
    print("地铁网络拓扑分析")
    print("="*50)
    
    stats = network_analyzer.get_network_stats()
    print(f"\n网络统计:")
    for key, value in stats.items():
        print(f"  {key}: {value}")
    
    print("\n关键站点分析 (Top 10):")
    key_stations = network_analyzer.find_key_stations(10)
    for i, (_, station) in enumerate(key_stations.iterrows(), 1):
        print(f"  {i}. {station['station_name']} - 综合评分: {station['combined_score']:.4f}")
    
    print("\n连通性分析:")
    connectivity = network_analyzer.analyze_connectivity()
    print(f"  关节点数量: {connectivity['articulation_points_count']}")
    print(f"  桥梁数量: {connectivity['bridges_count']}")
    print(f"  节点连通度: {connectivity['node_connectivity']}")
    print(f"  边连通度: {connectivity['edge_connectivity']}")
    
    if connectivity["articulation_points_count"] > 0:
        print(f"  关键关节点 (枢纽站): {connectivity['articulation_points'][:5]}")
    
    print("\n最短路径示例 (西直门 -> 国贸):")
    path_result = network_analyzer.find_shortest_path("西直门", "国贸", weight="distance")
    if path_result.get("success"):
        print(f"  路径: {' -> '.join(path_result['path'])}")
        print(f"  站点数: {path_result['stations_count']}")
        print(f"  总距离: {path_result['total_distance']} km")
    
    network_analyzer.save_network_analysis()
