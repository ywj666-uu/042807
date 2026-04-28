import pandas as pd
import numpy as np
from typing import Dict, List, Optional
import os


class MetroDataAnalyzer:
    def __init__(self, data_dir="./data"):
        self.data_dir = data_dir
        self.stations_df = None
        self.connections_df = None
        self.passenger_flow_df = None
        self.congestion_df = None
        self.convenience_df = None
        self._load_data()
    
    def _load_data(self):
        data_files = {
            "stations": "stations.csv",
            "connections": "connections.csv",
            "passenger_flow": "passenger_flow.csv",
            "congestion": "congestion.csv",
            "convenience": "convenience.csv"
        }
        
        for attr, filename in data_files.items():
            filepath = os.path.join(self.data_dir, filename)
            if os.path.exists(filepath):
                df = pd.read_csv(filepath, encoding="utf-8-sig")
                setattr(self, f"{attr}_df", df)
                print(f"Loaded: {filename} ({len(df)} records)")
            else:
                print(f"Warning: {filename} not found")
    
    def clean_data(self):
        if self.passenger_flow_df is not None:
            self.passenger_flow_df = self._clean_passenger_flow(self.passenger_flow_df)
        
        if self.congestion_df is not None:
            self.congestion_df = self._clean_congestion(self.congestion_df)
        
        print("数据清洗完成")
        return self
    
    def _clean_passenger_flow(self, df):
        df = df.copy()
        df["date"] = pd.to_datetime(df["date"])
        df["entry_flow"] = pd.to_numeric(df["entry_flow"], errors="coerce").fillna(0).astype(int)
        df["exit_flow"] = pd.to_numeric(df["exit_flow"], errors="coerce").fillna(0).astype(int)
        df["total_flow"] = df["entry_flow"] + df["exit_flow"]
        df = df.drop_duplicates(subset=["date", "station_name", "time_period"])
        return df
    
    def _clean_congestion(self, df):
        df = df.copy()
        df["congestion_index"] = pd.to_numeric(df["congestion_index"], errors="coerce").fillna(50.0)
        return df
    
    def get_station_stats(self, station_name: str) -> Dict:
        if self.passenger_flow_df is None:
            return {}
        
        station_flow = self.passenger_flow_df[
            self.passenger_flow_df["station_name"] == station_name
        ]
        
        if len(station_flow) == 0:
            return {"error": f"站点 {station_name} 不存在"}
        
        stats = {
            "station_name": station_name,
            "total_days": len(station_flow["date"].unique()),
            "avg_entry_flow": round(station_flow["entry_flow"].mean(), 0),
            "avg_exit_flow": round(station_flow["exit_flow"].mean(), 0),
            "avg_total_flow": round(station_flow["total_flow"].mean(), 0),
            "max_total_flow": int(station_flow["total_flow"].max()),
            "min_total_flow": int(station_flow["total_flow"].min())
        }
        
        period_stats = station_flow.groupby("time_period")["total_flow"].agg(["mean", "max", "min"])
        stats["period_stats"] = period_stats.to_dict("index")
        
        weekday_flow = station_flow[~station_flow["is_weekend"]]["total_flow"].mean()
        weekend_flow = station_flow[station_flow["is_weekend"]]["total_flow"].mean()
        stats["weekday_avg_flow"] = round(weekday_flow, 0) if not np.isnan(weekday_flow) else 0
        stats["weekend_avg_flow"] = round(weekend_flow, 0) if not np.isnan(weekend_flow) else 0
        
        return stats
    
    def get_top_stations_by_flow(self, top_n: int = 10, period: str = None) -> pd.DataFrame:
        if self.passenger_flow_df is None:
            return pd.DataFrame()
        
        df = self.passenger_flow_df.copy()
        
        if period:
            df = df[df["time_period"] == period]
        
        station_totals = df.groupby("station_name")["total_flow"].agg(["mean", "sum"]).reset_index()
        station_totals.columns = ["station_name", "avg_flow", "total_flow"]
        station_totals = station_totals.sort_values("avg_flow", ascending=False).head(top_n)
        
        return station_totals
    
    def analyze_peak_hours(self) -> Dict:
        if self.passenger_flow_df is None:
            return {}
        
        df = self.passenger_flow_df.copy()
        
        period_analysis = df.groupby("time_period").agg({
            "total_flow": ["mean", "median", "std"],
            "entry_flow": "mean",
            "exit_flow": "mean"
        }).round(0)
        
        period_analysis.columns = ["total_flow_mean", "total_flow_median", "total_flow_std", 
                                    "entry_flow_mean", "exit_flow_mean"]
        
        peak_periods = period_analysis.sort_values("total_flow_mean", ascending=False)
        
        return {
            "period_comparison": peak_periods.to_dict("index"),
            "busiest_period": peak_periods.index[0] if len(peak_periods) > 0 else None,
            "quietest_period": peak_periods.index[-1] if len(peak_periods) > 0 else None
        }
    
    def analyze_weekday_vs_weekend(self) -> Dict:
        if self.passenger_flow_df is None:
            return {}
        
        df = self.passenger_flow_df.copy()
        
        weekend_analysis = df.groupby("is_weekend").agg({
            "total_flow": ["mean", "median"],
            "entry_flow": "mean",
            "exit_flow": "mean"
        }).round(0)
        
        weekend_analysis.columns = ["total_flow_mean", "total_flow_median",
                                    "entry_flow_mean", "exit_flow_mean"]
        
        result = {
            "weekday": weekend_analysis.loc[False].to_dict() if False in weekend_analysis.index else {},
            "weekend": weekend_analysis.loc[True].to_dict() if True in weekend_analysis.index else {}
        }
        
        if result["weekday"] and result["weekend"]:
            weekday_avg = result["weekday"]["total_flow_mean"]
            weekend_avg = result["weekend"]["total_flow_mean"]
            if weekday_avg > 0:
                result["weekend_ratio"] = round(weekend_avg / weekday_avg, 2)
        
        return result
    
    def get_congestion_by_station(self, station_name: str, period: str = None) -> Dict:
        if self.congestion_df is None:
            return {}
        
        df = self.congestion_df.copy()
        df = df[df["station_name"] == station_name]
        
        if period:
            df = df[df["time_period"] == period]
        
        if len(df) == 0:
            return {"error": f"站点 {station_name} 没有拥挤度数据"}
        
        return {
            "station_name": station_name,
            "periods": df.to_dict("records"),
            "avg_congestion": round(df["congestion_index"].mean(), 1),
            "max_congestion": round(df["congestion_index"].max(), 1)
        }
    
    def get_most_congested_stations(self, top_n: int = 10, period: str = None) -> pd.DataFrame:
        if self.congestion_df is None:
            return pd.DataFrame()
        
        df = self.congestion_df.copy()
        
        if period:
            df = df[df["time_period"] == period]
        
        station_congestion = df.groupby("station_name")["congestion_index"].agg(
            ["mean", "max", "min"]
        ).reset_index()
        station_congestion.columns = ["station_name", "avg_congestion", "max_congestion", "min_congestion"]
        station_congestion = station_congestion.sort_values("avg_congestion", ascending=False).head(top_n)
        
        return station_congestion
    
    def analyze_transfer_stations(self) -> Dict:
        if self.convenience_df is None or self.congestion_df is None:
            return {}
        
        convenience = self.convenience_df.copy()
        congestion = self.congestion_df.copy()
        
        transfer_stations = convenience[convenience["is_transfer"]]
        non_transfer_stations = convenience[~convenience["is_transfer"]]
        
        avg_transfer_congestion = pd.merge(
            transfer_stations[["station_name", "convenience_score"]],
            congestion[["station_name", "congestion_index"]],
            on="station_name"
        ).groupby("station_name").agg({
            "convenience_score": "first",
            "congestion_index": "mean"
        })
        
        avg_non_transfer_congestion = pd.merge(
            non_transfer_stations[["station_name", "convenience_score"]],
            congestion[["station_name", "congestion_index"]],
            on="station_name"
        ).groupby("station_name").agg({
            "convenience_score": "first",
            "congestion_index": "mean"
        })
        
        return {
            "transfer_stations_count": len(transfer_stations),
            "non_transfer_stations_count": len(non_transfer_stations),
            "avg_transfer_congestion": round(avg_transfer_congestion["congestion_index"].mean(), 1),
            "avg_non_transfer_congestion": round(avg_non_transfer_congestion["congestion_index"].mean(), 1),
            "avg_transfer_convenience": round(transfer_stations["convenience_score"].mean(), 1),
            "most_convenient_transfers": transfer_stations.nlargest(5, "convenience_score")[
                ["station_name", "convenience_score", "line_count"]
            ].to_dict("records")
        }
    
    def generate_summary_report(self) -> Dict:
        report = {}
        
        if self.stations_df is not None:
            report["total_stations"] = len(self.stations_df)
            report["transfer_stations"] = len(self.stations_df[self.stations_df["is_transfer"]])
        
        peak_analysis = self.analyze_peak_hours()
        report["peak_hour_analysis"] = peak_analysis
        
        weekday_analysis = self.analyze_weekday_vs_weekend()
        report["weekday_vs_weekend"] = weekday_analysis
        
        transfer_analysis = self.analyze_transfer_stations()
        report["transfer_station_analysis"] = transfer_analysis
        
        top_stations = self.get_top_stations_by_flow(10)
        if not top_stations.empty:
            report["top_10_busiest_stations"] = top_stations.to_dict("records")
        
        most_congested = self.get_most_congested_stations(10, "早高峰")
        if not most_congested.empty:
            report["morning_peak_top_10_congested"] = most_congested.to_dict("records")
        
        return report
    
    def save_analysis_results(self, output_dir="./analysis_results"):
        import os
        os.makedirs(output_dir, exist_ok=True)
        
        top_stations = self.get_top_stations_by_flow(20)
        if not top_stations.empty:
            top_stations.to_csv(f"{output_dir}/top_stations_by_flow.csv", index=False, encoding="utf-8-sig")
        
        morning_congested = self.get_most_congested_stations(20, "早高峰")
        if not morning_congested.empty:
            morning_congested.to_csv(f"{output_dir}/morning_peak_congestion.csv", index=False, encoding="utf-8-sig")
        
        evening_congested = self.get_most_congested_stations(20, "晚高峰")
        if not evening_congested.empty:
            evening_congested.to_csv(f"{output_dir}/evening_peak_congestion.csv", index=False, encoding="utf-8-sig")
        
        summary = self.generate_summary_report()
        import json
        with open(f"{output_dir}/summary_report.json", "w", encoding="utf-8") as f:
            json.dump(summary, f, ensure_ascii=False, indent=2)
        
        print(f"分析结果已保存到: {output_dir}")
        return summary


if __name__ == "__main__":
    analyzer = MetroDataAnalyzer()
    analyzer.clean_data()
    
    print("\n" + "="*50)
    print("统计分析报告")
    print("="*50)
    
    summary = analyzer.generate_summary_report()
    
    print(f"\n总站点数: {summary.get('total_stations', 'N/A')}")
    print(f"换乘站数: {summary.get('transfer_stations', 'N/A')}")
    
    peak_analysis = summary.get('peak_hour_analysis', {})
    if peak_analysis.get('busiest_period'):
        print(f"\n最繁忙时段: {peak_analysis['busiest_period']}")
        print(f"最安静时段: {peak_analysis['quietest_period']}")
    
    transfer_analysis = summary.get('transfer_station_analysis', {})
    if transfer_analysis:
        print(f"\n换乘站平均拥挤度: {transfer_analysis.get('avg_transfer_congestion', 'N/A')}")
        print(f"非换乘站平均拥挤度: {transfer_analysis.get('avg_non_transfer_congestion', 'N/A')}")
    
    analyzer.save_analysis_results()
