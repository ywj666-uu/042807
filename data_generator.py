import random
import pandas as pd
import numpy as np
from datetime import datetime, timedelta
from config import LINES_CONFIG, STATION_IMPORTANCE, TIME_PERIODS


class MetroDataGenerator:
    def __init__(self):
        self.lines_config = LINES_CONFIG
        self.station_importance = STATION_IMPORTANCE
        self.time_periods = TIME_PERIODS
        self.all_stations = self._collect_all_stations()
        
    def _collect_all_stations(self):
        stations = {}
        for line_name, line_info in self.lines_config.items():
            for station in line_info["stations"]:
                if station not in stations:
                    stations[station] = {
                        "lines": [],
                        "is_transfer": False,
                        "importance": self.station_importance.get(station, random.randint(3, 6))
                    }
                stations[station]["lines"].append(line_name)
                if station in line_info.get("transfer_stations", {}):
                    stations[station]["is_transfer"] = True
        return stations
    
    def generate_stations_data(self):
        stations_list = []
        for station_name, station_info in self.all_stations.items():
            station_data = {
                "station_name": station_name,
                "lines": ",".join(station_info["lines"]),
                "line_count": len(station_info["lines"]),
                "is_transfer": station_info["is_transfer"],
                "importance": station_info["importance"],
                "x": random.uniform(0, 100),
                "y": random.uniform(0, 100)
            }
            stations_list.append(station_data)
        return pd.DataFrame(stations_list)
    
    def generate_connections_data(self):
        connections_list = []
        connection_id = 0
        
        for line_name, line_info in self.lines_config.items():
            stations = line_info["stations"]
            line_color = line_info["color"]
            
            for i in range(len(stations) - 1):
                station_from = stations[i]
                station_to = stations[i + 1]
                
                base_travel_time = random.randint(2, 5)
                distance = random.uniform(1.0, 3.5)
                
                connection_data = {
                    "connection_id": connection_id,
                    "line": line_name,
                    "station_from": station_from,
                    "station_to": station_to,
                    "distance_km": round(distance, 1),
                    "base_travel_time_min": base_travel_time,
                    "line_color": line_color,
                    "is_bidirectional": True
                }
                connections_list.append(connection_data)
                connection_id += 1
                
                reverse_connection = connection_data.copy()
                reverse_connection["connection_id"] = connection_id
                reverse_connection["station_from"] = station_to
                reverse_connection["station_to"] = station_from
                connections_list.append(reverse_connection)
                connection_id += 1
        
        transfer_connections = self._generate_transfer_connections(connection_id)
        connections_list.extend(transfer_connections)
        
        return pd.DataFrame(connections_list)
    
    def _generate_transfer_connections(self, start_id):
        transfer_connections = []
        connection_id = start_id
        
        station_transfers = {}
        for line_name, line_info in self.lines_config.items():
            transfer_stations = line_info.get("transfer_stations", {})
            for station, connected_lines in transfer_stations.items():
                if station not in station_transfers:
                    station_transfers[station] = set()
                for connected_line in connected_lines:
                    if connected_line in self.lines_config:
                        if station in self.lines_config[connected_line]["stations"]:
                            transfer_key = tuple(sorted([line_name, connected_line]))
                            station_transfers[station].add(transfer_key)
        
        for station, line_pairs in station_transfers.items():
            for line_pair in line_pairs:
                line1, line2 = line_pair
                transfer_time = random.randint(3, 8)
                
                transfer_data = {
                    "connection_id": connection_id,
                    "line": f"换乘_{line1}_{line2}",
                    "station_from": station,
                    "station_to": station,
                    "distance_km": 0.0,
                    "base_travel_time_min": transfer_time,
                    "line_color": "#808080",
                    "is_bidirectional": True,
                    "is_transfer": True
                }
                transfer_connections.append(transfer_data)
                connection_id += 1
        
        return transfer_connections
    
    def generate_passenger_flow_data(self, start_date=None, days=7):
        if start_date is None:
            start_date = datetime.now() - timedelta(days=days)
        
        flow_data = []
        
        for day in range(days):
            current_date = start_date + timedelta(days=day)
            day_name = current_date.strftime("%A")
            is_weekend = day_name in ["Saturday", "Sunday"]
            
            for station_name, station_info in self.all_stations.items():
                for period_name, period_info in self.time_periods.items():
                    base_flow = station_info["importance"] * random.randint(500, 1500)
                    congestion_factor = period_info["congestion_factor"]
                    
                    if is_weekend:
                        base_flow *= 0.6
                    
                    entry_flow = int(base_flow * congestion_factor * random.uniform(0.8, 1.2))
                    exit_flow = int(base_flow * congestion_factor * random.uniform(0.8, 1.2))
                    
                    flow_data.append({
                        "date": current_date.strftime("%Y-%m-%d"),
                        "day_of_week": day_name,
                        "is_weekend": is_weekend,
                        "station_name": station_name,
                        "time_period": period_name,
                        "entry_flow": entry_flow,
                        "exit_flow": exit_flow,
                        "total_flow": entry_flow + exit_flow
                    })
        
        return pd.DataFrame(flow_data)
    
    def generate_congestion_index(self, passenger_flow_df):
        congestion_data = []
        
        for period_name, period_info in self.time_periods.items():
            period_flow = passenger_flow_df[passenger_flow_df["time_period"] == period_name]
            
            for station_name, station_info in self.all_stations.items():
                station_flow = period_flow[period_flow["station_name"] == station_name]
                
                if len(station_flow) == 0:
                    continue
                
                avg_total_flow = station_flow["total_flow"].mean()
                max_possible_flow = station_info["importance"] * 5000
                
                base_congestion = min(100, (avg_total_flow / max_possible_flow) * 100)
                congestion_factor = period_info["congestion_factor"]
                final_congestion = min(100, base_congestion * congestion_factor)
                
                if final_congestion < 30:
                    congestion_level = "畅通"
                elif final_congestion < 60:
                    congestion_level = "舒适"
                elif final_congestion < 80:
                    congestion_level = "拥挤"
                else:
                    congestion_level = "非常拥挤"
                
                congestion_data.append({
                    "station_name": station_name,
                    "time_period": period_name,
                    "congestion_index": round(final_congestion, 1),
                    "congestion_level": congestion_level,
                    "avg_flow": round(avg_total_flow, 0)
                })
        
        return pd.DataFrame(congestion_data)
    
    def calculate_transfer_convenience(self, stations_df, connections_df):
        convenience_data = []
        
        for _, station_row in stations_df.iterrows():
            station_name = station_row["station_name"]
            line_count = station_row["line_count"]
            is_transfer = station_row["is_transfer"]
            
            transfer_connections = connections_df[
                (connections_df["station_from"] == station_name) & 
                (connections_df.get("is_transfer") == True)
            ]
            
            transfer_count = len(transfer_connections)
            avg_transfer_time = 0
            if transfer_count > 0:
                avg_transfer_time = transfer_connections["base_travel_time_min"].mean()
            
            if not is_transfer:
                convenience_score = 5.0
            else:
                convenience_score = 10 - (avg_transfer_time * 0.5 + line_count * 0.3)
                convenience_score = max(1.0, min(10.0, convenience_score))
            
            if convenience_score >= 8:
                convenience_level = "非常便捷"
            elif convenience_score >= 6:
                convenience_level = "便捷"
            elif convenience_score >= 4:
                convenience_level = "一般"
            else:
                convenience_level = "不便"
            
            convenience_data.append({
                "station_name": station_name,
                "line_count": line_count,
                "is_transfer": is_transfer,
                "transfer_routes_count": transfer_count,
                "avg_transfer_time_min": round(avg_transfer_time, 1),
                "convenience_score": round(convenience_score, 1),
                "convenience_level": convenience_level
            })
        
        return pd.DataFrame(convenience_data)
    
    def save_all_data(self, output_dir="./data"):
        import os
        os.makedirs(output_dir, exist_ok=True)
        
        stations_df = self.generate_stations_data()
        connections_df = self.generate_connections_data()
        passenger_flow_df = self.generate_passenger_flow_data()
        congestion_df = self.generate_congestion_index(passenger_flow_df)
        convenience_df = self.calculate_transfer_convenience(stations_df, connections_df)
        
        stations_df.to_csv(f"{output_dir}/stations.csv", index=False, encoding="utf-8-sig")
        connections_df.to_csv(f"{output_dir}/connections.csv", index=False, encoding="utf-8-sig")
        passenger_flow_df.to_csv(f"{output_dir}/passenger_flow.csv", index=False, encoding="utf-8-sig")
        congestion_df.to_csv(f"{output_dir}/congestion.csv", index=False, encoding="utf-8-sig")
        convenience_df.to_csv(f"{output_dir}/convenience.csv", index=False, encoding="utf-8-sig")
        
        print("数据生成完成！")
        print(f"站点数: {len(stations_df)}")
        print(f"连接数: {len(connections_df)}")
        print(f"客流记录数: {len(passenger_flow_df)}")
        
        return {
            "stations": stations_df,
            "connections": connections_df,
            "passenger_flow": passenger_flow_df,
            "congestion": congestion_df,
            "convenience": convenience_df
        }


if __name__ == "__main__":
    generator = MetroDataGenerator()
    data = generator.save_all_data()
