#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
增强版实时可视化界面
====================
集成实时数据流、预测模型和动态预警系统

新增功能：
1. 实时数据流监控面板
2. 预警闪烁动画
3. 预测拥挤度展示
4. 动态路径重算
5. 预警历史记录
"""

import tkinter as tk
from tkinter import ttk, messagebox, scrolledtext
import matplotlib.pyplot as plt
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg, NavigationToolbar2Tk
from matplotlib.figure import Figure
from matplotlib.patches import Circle
import networkx as nx
import pandas as pd
import numpy as np
import seaborn as sns
from typing import Dict, List, Optional, Set
from datetime import datetime, timedelta
import threading
import time
import os

from config import LINES_CONFIG, TIME_PERIODS
from visualization import MetroVisualizationApp

from realtime_data_stream import RealTimeDataStream, RealTimeData, APISimulator
from prediction_model import PredictionManager, PredictionResult
from alert_system import AlertSystem, Alert, AlertLevel, RouteUpdate

from async_event_engine import (
    AsyncEventEngine,
    EventBus,
    EventType,
    Event,
    DataBatch,
    WeightChangeDetector,
    RouteRecalculationTrigger
)

from adaptive_window_fusion import (
    AdaptiveWindowManager,
    MultiSourceDataFusionEngine,
    AdaptiveFusionEventEngine,
    QLearningAgent,
    WindowAction,
    VolatilityLevel,
    IceConditionLevel,
    SnowConditionLevel,
    FusionDataSource,
    WindowState,
    IceRoadCondition
)


class RealTimeMetroApp(MetroVisualizationApp):
    def __init__(self, root):
        self.realtime_stream: Optional[RealTimeDataStream] = None
        self.prediction_manager: Optional[PredictionManager] = None
        self.alert_system: Optional[AlertSystem] = None
        self.api_simulator: Optional[APISimulator] = None
        
        self.realtime_congestion: Dict[str, float] = {}
        self.predicted_congestion: Dict[str, Dict] = {}
        self.alert_stations: Set[str] = set()
        self.flash_state: bool = True
        self.flash_timer_id = None
        
        self.is_realtime_mode: bool = False
        self.monitored_route_id: Optional[str] = None
        
        self.realtime_update_counter = 0
        
        self.async_engine: Optional[AsyncEventEngine] = None
        self.adaptive_fusion_engine: Optional[AdaptiveFusionEventEngine] = None
        self._engine_initialized = False
        
        self._last_aggregated_weights: Dict[str, float] = {}
        self._high_risk_stations_cache: List[str] = []
        
        self._fusion_weights: Dict[str, float] = {}
        self._ice_hazard_detected: bool = False
        
        super().__init__(root)
    
    def create_main_layout(self):
        main_frame = ttk.Frame(self.root, padding="10")
        main_frame.pack(fill=tk.BOTH, expand=True)
        
        title_frame = ttk.Frame(main_frame)
        title_frame.pack(fill=tk.X, pady=(0, 10))
        
        title_label = ttk.Label(title_frame, 
                                text="🚇 城市脉搏 - 地铁通勤智能分析与可视化平台 【实时模式】", 
                                style='Title.TLabel')
        title_label.pack(side=tk.LEFT)
        
        self.mode_indicator = ttk.Label(title_frame, text="⚪ 静态模式", 
                                         font=('Microsoft YaHei UI', 10, 'bold'))
        self.mode_indicator.pack(side=tk.RIGHT, padx=10)
        
        self.realtime_control_frame = ttk.LabelFrame(main_frame, text="🔴 实时控制", padding="10")
        self.realtime_control_frame.pack(fill=tk.X, pady=(0, 10))
        
        self.create_realtime_controls()
        
        self.notebook = ttk.Notebook(main_frame)
        self.notebook.pack(fill=tk.BOTH, expand=True)
        
        self.create_network_tab()
        self.create_congestion_tab()
        self.create_path_tab()
        self.create_alert_tab()
        self.create_analysis_tab()
        
        status_frame = ttk.Frame(main_frame)
        status_frame.pack(fill=tk.X, pady=(10, 0))
        
        self.status_label = ttk.Label(status_frame, text="就绪", style='Info.TLabel')
        self.status_label.pack(side=tk.LEFT)
        
        self.realtime_status_label = ttk.Label(status_frame, text="", 
                                                 font=('Microsoft YaHei UI', 10))
        self.realtime_status_label.pack(side=tk.RIGHT)
    
    def create_realtime_controls(self):
        control_frame = self.realtime_control_frame
        
        left_frame = ttk.Frame(control_frame)
        left_frame.pack(side=tk.LEFT, fill=tk.Y)
        
        ttk.Button(left_frame, text="▶ 启动实时模式", style='Action.TButton',
                  command=self.start_realtime_mode).pack(side=tk.LEFT, padx=5)
        
        ttk.Button(left_frame, text="⏹ 停止实时模式", style='Action.TButton',
                  command=self.stop_realtime_mode).pack(side=tk.LEFT, padx=5)
        
        ttk.Separator(left_frame, orient=tk.VERTICAL).pack(side=tk.LEFT, padx=15, fill=tk.Y)
        
        ttk.Label(left_frame, text="更新间隔:", style='Header.TLabel').pack(side=tk.LEFT, padx=5)
        
        self.update_interval_var = tk.StringVar(value="5")
        interval_combo = ttk.Combobox(left_frame, textvariable=self.update_interval_var,
                                        values=["2", "3", "5", "10"],
                                        state='readonly', width=8)
        interval_combo.pack(side=tk.LEFT, padx=5)
        interval_combo.bind('<<ComboboxSelected>>', self.on_interval_change)
        
        ttk.Label(left_frame, text="秒", style='Info.TLabel').pack(side=tk.LEFT)
        
        ttk.Separator(left_frame, orient=tk.VERTICAL).pack(side=tk.LEFT, padx=15, fill=tk.Y)
        
        ttk.Label(left_frame, text="预警阈值:", style='Header.TLabel').pack(side=tk.LEFT, padx=5)
        
        self.alert_threshold_var = tk.StringVar(value="75")
        threshold_spin = ttk.Spinbox(left_frame, from_=50, to=95, increment=5,
                                      textvariable=self.alert_threshold_var, width=8)
        threshold_spin.pack(side=tk.LEFT, padx=5)
        
        ttk.Label(left_frame, text="%", style='Info.TLabel').pack(side=tk.LEFT)
        
        right_frame = ttk.Frame(control_frame)
        right_frame.pack(side=tk.RIGHT, fill=tk.Y)
        
        self.alert_count_label = ttk.Label(right_frame, text="⚠️ 当前预警: 0", 
                                            font=('Microsoft YaHei UI', 10, 'bold'),
                                            foreground='#FF6B6B')
        self.alert_count_label.pack(side=tk.RIGHT, padx=10)
        
        self.data_count_label = ttk.Label(right_frame, text="📊 数据点: 0", 
                                           font=('Microsoft YaHei UI', 10))
        self.data_count_label.pack(side=tk.RIGHT, padx=10)
    
    def create_alert_tab(self):
        alert_frame = ttk.Frame(self.notebook, padding="10")
        self.notebook.add(alert_frame, text="🚨 预警中心")
        
        control_frame = ttk.LabelFrame(alert_frame, text="预警控制", padding="10")
        control_frame.pack(fill=tk.X, pady=(0, 10))
        
        ttk.Button(control_frame, text="查看活跃预警", style='Action.TButton',
                  command=self.show_active_alerts).pack(side=tk.LEFT, padx=5)
        
        ttk.Button(control_frame, text="查看预警历史", style='Action.TButton',
                  command=self.show_alert_history).pack(side=tk.LEFT, padx=5)
        
        ttk.Button(control_frame, text="高风险站点检测", style='Action.TButton',
                  command=self.check_high_risk_stations).pack(side=tk.LEFT, padx=5)
        
        ttk.Button(control_frame, text="确认所有预警", style='Action.TButton',
                  command=self.acknowledge_all_alerts).pack(side=tk.RIGHT, padx=5)
        
        content_frame = ttk.Frame(alert_frame)
        content_frame.pack(fill=tk.BOTH, expand=True)
        
        left_panel = ttk.LabelFrame(content_frame, text="实时预警流", padding="10")
        left_panel.pack(side=tk.LEFT, fill=tk.BOTH, expand=True, padx=(0, 5))
        
        self.alert_stream_text = scrolledtext.ScrolledText(left_panel, 
                                                              font=('Consolas', 9),
                                                              wrap=tk.WORD,
                                                              bg='#1E1E1E',
                                                              fg='#FFFFFF')
        self.alert_stream_text.pack(fill=tk.BOTH, expand=True)
        
        self.alert_stream_text.tag_configure('info', foreground='#4ECDC4')
        self.alert_stream_text.tag_configure('warning', foreground='#FFA07A')
        self.alert_stream_text.tag_configure('danger', foreground='#FF6B6B')
        self.alert_stream_text.tag_configure('critical', foreground='#FF0000', font=('Consolas', 9, 'bold'))
        self.alert_stream_text.tag_configure('timestamp', foreground='#888888')
        
        right_panel = ttk.LabelFrame(content_frame, text="预警统计", padding="10")
        right_panel.pack(side=tk.RIGHT, fill=tk.BOTH, expand=True, padx=(5, 0))
        
        self.alert_stats_text = scrolledtext.ScrolledText(right_panel,
                                                           font=('Microsoft YaHei UI', 10),
                                                           wrap=tk.WORD)
        self.alert_stats_text.pack(fill=tk.BOTH, expand=True)
        
        self.add_alert_message("系统就绪，等待实时模式启动...", "info")
        self.update_alert_stats()
    
    def start_realtime_mode(self):
        if self.is_realtime_mode:
            messagebox.showinfo("提示", "实时模式已经在运行中")
            return
        
        try:
            interval = int(self.update_interval_var.get())
            threshold = float(self.alert_threshold_var.get())
        except ValueError:
            messagebox.showerror("错误", "请输入有效的数值")
            return
        
        self.status_label.config(text="正在初始化实时系统...")
        self.root.update()
        
        try:
            if self.realtime_stream is None:
                self.realtime_stream = RealTimeDataStream(update_interval=interval)
            
            if self.prediction_manager is None:
                self.prediction_manager = PredictionManager()
                self.prediction_manager.train_all_stations()
            
            if self.alert_system is None:
                self.alert_system = AlertSystem(
                    data_stream=self.realtime_stream,
                    prediction_manager=self.prediction_manager,
                    path_recommender=self.path_recommender
                )
                self.alert_system.set_thresholds(
                    warning=threshold - 10,
                    danger=threshold,
                    critical=threshold + 10
                )
            
            self.api_simulator = APISimulator(self.realtime_stream)
            
            self._init_async_engine(threshold)
            
            self.realtime_stream.subscribe(self.on_realtime_data)
            self.alert_system.subscribe_alerts(self.on_alert)
            self.alert_system.subscribe_route_updates(self.on_route_update)
            
            self.realtime_stream.start()
            self.alert_system.start_monitoring()
            
            if self.adaptive_fusion_engine:
                self.adaptive_fusion_engine.start()
            elif self.async_engine:
                self.async_engine.start()
            
            self.is_realtime_mode = True
            self.mode_indicator.config(text="🔴 实时模式", foreground='#FF0000')
            
            self.start_flash_animation()
            
            self.add_alert_message("实时模式已启动！", "info")
            self.add_alert_message(f"更新间隔: {interval}秒, 预警阈值: {threshold}%", "info")
            
            if self.adaptive_fusion_engine:
                self.add_alert_message("架构: 动态自适应窗口 + 多源融合 + RL智能", "info")
            else:
                self.add_alert_message(f"架构: 异步事件驱动 + 5秒滑动窗口 + 条件触发", "info")
            
            self.status_label.config(text="实时模式已启动")
            
        except Exception as e:
            messagebox.showerror("错误", f"启动实时模式失败: {e}")
            import traceback
            traceback.print_exc()
            self.stop_realtime_mode()
    
    def stop_realtime_mode(self):
        if not self.is_realtime_mode:
            return
        
        self.status_label.config(text="正在停止实时模式...")
        
        try:
            if self.adaptive_fusion_engine:
                self.adaptive_fusion_engine.stop()
                self._engine_initialized = False
                
            if self.async_engine:
                self.async_engine.stop()
                self._async_engine_initialized = False
            
            if self.alert_system:
                self.alert_system.stop_monitoring()
            
            if self.realtime_stream:
                self.realtime_stream.stop()
            
            self.stop_flash_animation()
            
            self.is_realtime_mode = False
            self.mode_indicator.config(text="⚪ 静态模式", foreground='black')
            
            self.add_alert_message("实时模式已停止", "warning")
            
            if self.alert_system:
                stats = self.alert_system.get_stats()
                self.add_alert_message(f"本次会话统计: {stats['total_alerts_generated']} 个预警", "info")
            
            if self.adaptive_fusion_engine:
                engine_stats = self.adaptive_fusion_engine.get_stats()
                self.add_alert_message(
                    f"自适应引擎: 窗口调整 {engine_stats['window_manager']['window_counter']} 个",
                    "info"
                )
                if "fusion_engine" in engine_stats:
                    hazardous = engine_stats.get("hazardous_stations", [])
                    if hazardous:
                        self.add_alert_message(
                            f"冰雪特情: {len(hazardous)} 个危险站点",
                            "warning"
                        )
            
            elif self.async_engine:
                engine_stats = self.async_engine.get_stats()
                self.add_alert_message(
                    f"异步引擎: {engine_stats['batch_processor']['completed_tasks_count']} 个任务完成", 
                    "info"
                )
            
            self.status_label.config(text="实时模式已停止")
            
        except Exception as e:
            messagebox.showerror("错误", f"停止实时模式时出错: {e}")
    
    def on_interval_change(self, event):
        if self.realtime_stream and self.is_realtime_mode:
            try:
                new_interval = int(self.update_interval_var.get())
                self.realtime_stream.update_interval = new_interval
                self.add_alert_message(f"更新间隔已更改为: {new_interval}秒", "info")
            except ValueError:
                pass
    
    def _init_async_engine(self, threshold: float):
        if self._engine_initialized:
            return
            
        self.adaptive_fusion_engine = AdaptiveFusionEventEngine(
            enable_rl=True,
            enable_fusion=True,
            initial_window_seconds=5.0,
            congestion_threshold=threshold,
            significant_change_threshold=15.0,
            max_workers=4
        )
        
        self.adaptive_fusion_engine.window_manager.on_window_closed(
            self._on_adaptive_window_closed
        )
        
        if self.adaptive_fusion_engine.fusion_engine:
            self.adaptive_fusion_engine.fusion_engine.register_fusion_callback(
                self._on_fusion_data_update
            )
        
        self._engine_initialized = True
        self.add_alert_message("[自适应融合引擎] 初始化完成", "info")
        self.add_alert_message(f"  - 动态窗口: 1-5秒自适应", "info")
        self.add_alert_message(f"  - 脉冲模式: 波动率≥25%时自动压缩", "info")
        self.add_alert_message(f"  - 多源融合: 气象局+路面传感器已启用", "info")
        
    def on_realtime_data(self, data_points: List[RealTimeData]):
        for dp in data_points:
            self.realtime_congestion[dp.station_name] = dp.congestion_index
        
        self.realtime_update_counter += 1
        
        if self.adaptive_fusion_engine and self._engine_initialized:
            for dp in data_points:
                self.adaptive_fusion_engine.submit_data(dp)
        elif self.async_engine and self._async_engine_initialized:
            for dp in data_points:
                self.async_engine.submit_data(dp)
        else:
            self._execute_closed_loop_legacy(data_points)
        
        self.root.after(0, self.update_realtime_display)
    
    def _execute_closed_loop_legacy(self, data_points: List[RealTimeData]):
        if not self.is_realtime_mode:
            return
        
        loop_step = self.realtime_update_counter % 5
        
        if loop_step == 1:
            self._loop_step1_data_ingestion(data_points)
        
        if loop_step == 2:
            self._loop_step2_incremental_training(data_points)
        
        if loop_step == 3:
            self._loop_step3_risk_prediction()
        
        if loop_step == 4:
            self._loop_step4_route_recalculation()
        
        if loop_step == 0:
            self._loop_step5_user_notification()
    
    def _loop_step1_data_ingestion(self, data_points: List[RealTimeData]):
        if not data_points:
            return
        
        if self.path_recommender:
            current_period = self._determine_current_period()
            
            realtime_weights = {}
            for dp in data_points:
                realtime_weights[dp.station_name] = dp.congestion_index
            
            if realtime_weights:
                self.path_recommender.inject_prediction_weights(
                    prediction_data=realtime_weights,
                    period=current_period,
                    merge_strategy="prediction_bias"
                )
    
    def _loop_step2_incremental_training(self, data_points: List[RealTimeData]):
        if not self.prediction_manager or not data_points:
            return
        
        training_data = []
        for dp in data_points:
            training_data.append({
                "station_name": dp.station_name,
                "timestamp": dp.timestamp,
                "congestion_index": dp.congestion_index,
                "total_flow": dp.total_flow
            })
        
        if training_data:
            df = pd.DataFrame(training_data)
            
            for station in df["station_name"].unique():
                if station not in self.prediction_manager.predictors:
                    station_df = df[df["station_name"] == station]
                    if len(station_df) >= 5:
                        self.prediction_manager.train_station(station, station_df)
    
    def _loop_step3_risk_prediction(self):
        if not self.prediction_manager:
            return
        
        threshold = float(self.alert_threshold_var.get())
        
        high_risk = self.prediction_manager.find_high_risk_stations(
            threshold=threshold,
            horizon_hours=2
        )
        
        if high_risk and self.path_recommender:
            predicted_weights = {}
            for risk in high_risk:
                predicted_weights[risk["station_name"]] = risk["predicted_congestion"]
            
            if predicted_weights:
                current_period = self._determine_current_period()
                self.path_recommender.inject_prediction_weights(
                    prediction_data=predicted_weights,
                    period=current_period,
                    merge_strategy="replace"
                )
    
    def _loop_step4_route_recalculation(self):
        if not self.path_recommender:
            return
        
        monitored_route = self.path_recommender.get_monitored_route()
        if not monitored_route:
            return
        
        threshold = float(self.alert_threshold_var.get())
        period = monitored_route.get("period", "平峰")
        
        def on_route_changed(result):
            if result["path_changed"]:
                old_path_str = " -> ".join(result["old_path"])
                new_path_str = " -> ".join(result["new_path"])
                
                self.root.after(0, lambda: self._notify_route_change(
                    old_path=old_path_str,
                    new_path=new_path_str,
                    reason=result["reason"],
                    new_recommendation=result["new_recommendation"]
                ))
        
        result = self.path_recommender.check_route_risk_and_recalculate(
            risk_threshold=threshold,
            period=period,
            notify_callback=on_route_changed
        )
        
        if result and result["path_changed"]:
            self.root.after(0, self._refresh_path_display)
    
    def _loop_step5_user_notification(self):
        if self.alert_system:
            stats = self.alert_system.get_stats()
            
            if stats.get("active_alerts_count", 0) > 0:
                self.status_label.config(
                    text=f"⚠️ 系统检测到 {stats['active_alerts_count']} 个活跃预警，正在监控路线..."
                )
        
        if self.path_recommender:
            monitored_route = self.path_recommender.get_monitored_route()
            if monitored_route:
                last_recalc = monitored_route.get("last_recalculated")
                if last_recalc:
                    elapsed = (datetime.now() - last_recalc).total_seconds()
                    if elapsed < 60:
                        self.add_alert_message(
                            f"[监控] 路线已最近更新 ({int(elapsed)}秒前)", 
                            "info"
                        )
    
    def _async_batch_training_handler(self, batch: DataBatch) -> Dict:
        if not self.prediction_manager:
            return {"status": "skipped", "reason": "no_prediction_manager"}
        
        aggregates = batch.get_station_aggregates()
        
        training_data = []
        for station, agg in aggregates.items():
            training_data.append({
                "station_name": station,
                "timestamp": batch.end_time,
                "congestion_index": agg["avg"],
                "total_flow": agg["count"] * 100
            })
        
        if not training_data:
            return {"status": "skipped", "reason": "no_data"}
        
        df = pd.DataFrame(training_data)
        
        trained_count = 0
        for station in df["station_name"].unique():
            if station not in self.prediction_manager.predictors:
                station_df = df[df["station_name"] == station]
                if len(station_df) >= 1:
                    try:
                        self.prediction_manager.train_station(station, station_df)
                        trained_count += 1
                    except Exception as e:
                        print(f"[异步训练] 训练 {station} 失败: {e}")
        
        return {
            "status": "completed",
            "batch_id": batch.batch_id,
            "stations_processed": len(aggregates),
            "new_stations_trained": trained_count,
            "window_duration_seconds": (batch.end_time - batch.start_time).total_seconds()
        }
    
    def _async_weight_update_handler(self, batch: DataBatch) -> Dict:
        if not self.path_recommender:
            return {"status": "skipped", "reason": "no_path_recommender"}
        
        aggregates = batch.get_station_aggregates()
        
        current_period = self._determine_current_period()
        
        realtime_weights = {}
        for station, agg in aggregates.items():
            realtime_weights[station] = agg["latest"]
        
        self._last_aggregated_weights = dict(realtime_weights)
        
        if realtime_weights:
            self.path_recommender.inject_prediction_weights(
                prediction_data=realtime_weights,
                period=current_period,
                merge_strategy="prediction_bias"
            )
        
        return {
            "status": "completed",
            "batch_id": batch.batch_id,
            "stations_updated": len(realtime_weights),
            "period": current_period,
            "sample_count": batch.total_points
        }
    
    def _on_window_closed_event(self, event: Event):
        batch = event.data.get("batch")
        if not batch:
            return
        
        def update_ui():
            self.add_alert_message(
                f"[滑动窗口] 窗口 {batch.batch_id} 已关闭: {batch.total_points} 个数据点, {batch.station_count} 个站点",
                "info"
            )
        
        self.root.after(0, update_ui)
        
        self._async_risk_detection()
    
    def _async_risk_detection(self) -> Dict:
        if not self.prediction_manager:
            return {"status": "skipped", "reason": "no_prediction_manager"}
        
        try:
            threshold = float(self.alert_threshold_var.get())
        except ValueError:
            threshold = 70.0
        
        high_risk = self.prediction_manager.find_high_risk_stations(
            threshold=threshold,
            horizon_hours=2
        )
        
        if high_risk:
            self._high_risk_stations_cache = [r["station_name"] for r in high_risk]
            
            if self.path_recommender:
                predicted_weights = {}
                for risk in high_risk:
                    predicted_weights[risk["station_name"]] = risk["predicted_congestion"]
                
                if predicted_weights:
                    current_period = self._determine_current_period()
                    self.path_recommender.inject_prediction_weights(
                        prediction_data=predicted_weights,
                        period=current_period,
                        merge_strategy="replace"
                    )
        
        return {
            "status": "completed",
            "high_risk_count": len(high_risk),
            "high_risk_stations": [r["station_name"] for r in high_risk],
            "threshold": threshold
        }
    
    def _on_high_risk_event(self, event: Event):
        stations = event.data.get("stations", [])
        
        def update_ui():
            if stations:
                self.add_alert_message(
                    f"[风险预警] 检测到 {len(stations)} 个高风险站点: {', '.join(stations[:3])}",
                    "danger"
                )
                
                self._check_and_trigger_conditional_route_recalc()
        
        self.root.after(0, update_ui)
    
    def _on_weight_change_event(self, event: Event):
        stations = event.data.get("stations", [])
        
        def update_ui():
            if stations:
                self.add_alert_message(
                    f"[权重变化] {len(stations)} 个站点权重发生显著变化: {', '.join(stations[:3])}",
                    "warning"
                )
                
                self._check_and_trigger_conditional_route_recalc()
        
        self.root.after(0, update_ui)
    
    def _on_route_recalc_needed_event(self, event: Event):
        trigger_result = event.data
        
        def update_ui():
            if trigger_result.get("should_recalculate"):
                reason = trigger_result.get("reason", "unknown")
                self.add_alert_message(
                    f"[条件触发] 需要重新计算路线，原因: {reason}",
                    "warning"
                )
                
                self._execute_conditional_route_recalculation()
        
        self.root.after(0, update_ui)
    
    def _on_batch_complete_event(self, event: Event):
        result = event.data
        
        def update_ui():
            if result.get("success"):
                task_name = result.get("task_name", "unknown")
                elapsed = result.get("elapsed_seconds", 0)
                
                if task_name == "batch_training":
                    stats = result.get("result", {})
                    if stats:
                        self.add_alert_message(
                            f"[异步训练] 完成: 处理 {stats.get('stations_processed', 0)} 个站点, 新训练 {stats.get('new_stations_trained', 0)} 个",
                            "info"
                        )
                elif task_name == "weight_update":
                    stats = result.get("result", {})
                    if stats:
                        self.add_alert_message(
                            f"[权重更新] 完成: 更新 {stats.get('stations_updated', 0)} 个站点权重",
                            "info"
                        )
        
        self.root.after(0, update_ui)
    
    def _check_and_trigger_conditional_route_recalc(self):
        if not self.path_recommender or not self.async_engine:
            return
        
        monitored_route = self.path_recommender.get_monitored_route()
        if not monitored_route:
            return
        
        route_path = monitored_route.get("path", [])
        
        trigger_result = self.async_engine.check_and_trigger_route_recalculation(
            monitored_route_exists=True,
            high_risk_stations=self._high_risk_stations_cache,
            current_weights=self._last_aggregated_weights,
            route_path=route_path
        )
        
        return trigger_result
    
    def _execute_conditional_route_recalculation(self):
        if not self.path_recommender:
            return
        
        monitored_route = self.path_recommender.get_monitored_route()
        if not monitored_route:
            return
        
        try:
            threshold = float(self.alert_threshold_var.get())
        except ValueError:
            threshold = 70.0
        
        period = monitored_route.get("period", "平峰")
        
        def on_route_changed(result):
            if result["path_changed"]:
                old_path_str = " -> ".join(result["old_path"])
                new_path_str = " -> ".join(result["new_path"])
                
                self.root.after(0, lambda: self._notify_route_change(
                    old_path=old_path_str,
                    new_path=new_path_str,
                    reason=result["reason"],
                    new_recommendation=result["new_recommendation"]
                ))
        
        result = self.path_recommender.check_route_risk_and_recalculate(
            risk_threshold=threshold,
            period=period,
            notify_callback=on_route_changed
        )
        
        if result and result["path_changed"]:
            if self.adaptive_fusion_engine:
                self.adaptive_fusion_engine.route_trigger.record_recalculation()
            elif self.async_engine:
                self.async_engine.route_trigger.record_recalculation()
            
            self.root.after(0, self._refresh_path_display)
            
            self.add_alert_message(
                f"[条件触发重算] 路线已更新，原因: {result.get('reason', '未知')}",
                "danger"
            )
        else:
            self.add_alert_message(
                "[条件触发重算] 检查完成，路线无需调整",
                "info"
            )
        
        return result
    
    def _on_adaptive_window_closed(self, batch: Any, window_state: Any):
        def update_ui():
            window_info = window_state.window_duration_seconds
            volatility = window_state.volatility_level.value
            action = window_state.action_taken.value
            
            msg = f"[动态窗口] {batch.batch_id}: {batch.total_points}点, 窗口:{window_info:.1f}秒, 波动率:{volatility}"
            self.add_alert_message(msg, "info")
            
            if window_state.action_taken in [WindowAction.SHRINK, WindowAction.EXPAND]:
                self.add_alert_message(
                    f"  窗口{action}: 从{window_state.window_duration_seconds:.1f}秒调整",
                    "info"
                )
            
            if self.adaptive_fusion_engine and self.adaptive_fusion_engine.window_manager._pulse_mode_active:
                self.add_alert_message(
                    "  ⚠️ 脉冲模式激活: 检测到数据波动率飙升，窗口压缩至1秒",
                    "warning"
                )
        
        self.root.after(0, update_ui)
        
        self._process_batch_training(batch)
        self._process_batch_weight_update(batch)
        self._async_risk_detection()
        self._check_fusion_trigger()
    
    def _process_batch_training(self, batch: Any):
        if not self.prediction_manager:
            return
        
        aggregates = batch.get_station_aggregates()
        
        training_data = []
        for station, agg in aggregates.items():
            training_data.append({
                "station_name": station,
                "timestamp": batch.end_time,
                "congestion_index": agg["avg"],
                "total_flow": agg["count"] * 100
            })
        
        if not training_data:
            return
        
        import pandas as pd
        df = pd.DataFrame(training_data)
        
        trained_count = 0
        for station in df["station_name"].unique():
            if station not in self.prediction_manager.predictors:
                station_df = df[df["station_name"] == station]
                if len(station_df) >= 1:
                    try:
                        self.prediction_manager.train_station(station, station_df)
                        trained_count += 1
                    except Exception as e:
                        print(f"[自适应训练] 训练 {station} 失败: {e}")
        
        if trained_count > 0:
            self.root.after(0, lambda: self.add_alert_message(
                f"[自适应训练] 新训练 {trained_count} 个站点模型",
                "info"
            ))
    
    def _process_batch_weight_update(self, batch: Any):
        if not self.path_recommender:
            return
        
        aggregates = batch.get_station_aggregates()
        
        current_period = self._determine_current_period()
        
        realtime_weights = {}
        for station, agg in aggregates.items():
            realtime_weights[station] = agg["latest"]
        
        self._last_aggregated_weights = dict(realtime_weights)
        
        if realtime_weights:
            self.path_recommender.inject_prediction_weights(
                prediction_data=realtime_weights,
                period=current_period,
                merge_strategy="prediction_bias"
            )
    
    def _on_fusion_data_update(self, weight_adjustments: Dict[str, float]):
        def update_ui():
            if weight_adjustments:
                max_multiplier = max(weight_adjustments.values()) if weight_adjustments else 1.0
                
                self.add_alert_message(
                    f"[多源融合] 检测到冰雪特情，{len(weight_adjustments)} 个站点权重调整",
                    "warning"
                )
                self.add_alert_message(
                    f"  最大权重乘数: {max_multiplier:.1f}x",
                    "warning"
                )
                
                if max_multiplier >= 3.0:
                    self.add_alert_message(
                        "  ⚠️ 危险级别: 地面接驳权重提升300%，已触发路径重算",
                        "danger"
                    )
                    
                    self._ice_hazard_detected = True
                    self._fusion_weights = dict(weight_adjustments)
                    
                    self._inject_fusion_weights()
                    self._force_route_recalculation_for_ice()
        
        self.root.after(0, update_ui)
    
    def _check_fusion_trigger(self):
        if not self.adaptive_fusion_engine or not self.adaptive_fusion_engine.fusion_engine:
            return
        
        monitored_route = self.path_recommender.get_monitored_route() if self.path_recommender else None
        route_path = monitored_route.get("path", []) if monitored_route else []
        
        needs_recalc, details = self.adaptive_fusion_engine.check_fusion_trigger(route_path)
        
        if needs_recalc:
            def notify():
                affected = details.get("affected_stations", [])
                max_mult = details.get("max_weight_multiplier", 1.0)
                
                self.add_alert_message(
                    f"[冰雪特情] 监控路线中 {len(affected)} 个站点危险",
                    "danger"
                )
                self.add_alert_message(
                    f"  权重乘数: {max_mult:.1f}x, 触发路径重算",
                    "danger"
                )
                
                self._inject_fusion_weights()
                self._force_route_recalculation_for_ice()
            
            self.root.after(0, notify)
    
    def _inject_fusion_weights(self):
        if not self.path_recommender:
            return
        
        fusion_weights = {}
        
        if self.adaptive_fusion_engine:
            fusion_weights = self.adaptive_fusion_engine.get_fusion_weight_adjustments()
        
        if not fusion_weights:
            return
        
        current_period = self._determine_current_period()
        
        base_weights = dict(self._last_aggregated_weights) if self._last_aggregated_weights else {}
        
        adjusted_weights = {}
        for station, base in base_weights.items():
            multiplier = fusion_weights.get(station, 1.0)
            adjusted_weights[station] = base * multiplier
        
        for station, multiplier in fusion_weights.items():
            if station not in adjusted_weights:
                adjusted_weights[station] = 50.0 * multiplier
        
        if adjusted_weights:
            self.path_recommender.inject_prediction_weights(
                prediction_data=adjusted_weights,
                period=current_period,
                merge_strategy="replace"
            )
            
            self.add_alert_message(
                f"[权重注入] 融合冰雪特情权重: {len(adjusted_weights)} 个站点",
                "info"
            )
    
    def _force_route_recalculation_for_ice(self):
        if not self.path_recommender:
            return
        
        monitored_route = self.path_recommender.get_monitored_route()
        if not monitored_route:
            return
        
        try:
            threshold = float(self.alert_threshold_var.get())
        except ValueError:
            threshold = 70.0
        
        period = monitored_route.get("period", "平峰")
        
        def on_route_changed(result):
            if result["path_changed"]:
                old_path_str = " -> ".join(result["old_path"])
                new_path_str = " -> ".join(result["new_path"])
                
                self.root.after(0, lambda: self._notify_route_change(
                    old_path=old_path_str,
                    new_path=new_path_str,
                    reason=f"冰雪特情: {result['reason']}",
                    new_recommendation=result["new_recommendation"]
                ))
        
        result = self.path_recommender.check_route_risk_and_recalculate(
            risk_threshold=threshold,
            period=period,
            notify_callback=on_route_changed
        )
        
        if result and result["path_changed"]:
            if self.adaptive_fusion_engine:
                self.adaptive_fusion_engine.route_trigger.record_recalculation()
            
            self.root.after(0, self._refresh_path_display)
            
            self.add_alert_message(
                f"[冰雪特情重算] 路线已更新，原因: {result.get('reason', '未知')}",
                "danger"
            )
        
        return result
    
    def _determine_current_period(self) -> str:
        hour = datetime.now().hour
        
        if 7 <= hour < 9:
            return "早高峰"
        elif 9 <= hour < 17:
            return "平峰"
        elif 17 <= hour < 19:
            return "晚高峰"
        else:
            return "夜间"
    
    def _notify_route_change(self, old_path: str, new_path: str, reason: str, new_recommendation: Dict):
        self.add_alert_message(
            f"🔄 路线已自动更新! 原因: {reason}",
            "danger"
        )
        self.add_alert_message(
            f"  原路线: {old_path}",
            "warning"
        )
        self.add_alert_message(
            f"  新路线: {new_path}",
            "info"
        )
        
        if hasattr(self, 'current_recommendations'):
            self.current_recommendations = [new_recommendation]
            self.display_path_details(new_recommendation)
            
            self.highlighted_path = new_recommendation["result"]["path"]
            self.refresh_network_plot()
    
    def _refresh_path_display(self):
        if not hasattr(self, 'current_recommendations') or not self.current_recommendations:
            return
        
        best = self.current_recommendations[0]
        path = best["result"]["path"]
        
        start = best["result"]["path"][0] if path else ""
        end = best["result"]["path"][-1] if len(path) > 1 else start
        period = self.path_period_var.get()
        
        self.path_detail_text.delete(1.0, tk.END)
        self.display_path_details(best)
        
        self.highlighted_path = path
        self.refresh_network_plot()
        
        self.status_label.config(text=f"路线已更新: {start} -> {end}")
    
    def on_alert(self, alert: Alert):
        timestamp = datetime.now().strftime("%H:%M:%S")
        
        level_tag = alert.alert_level.value
        
        if alert.predicted:
            pred_tag = "[预测]"
        else:
            pred_tag = "[实时]"
        
        message = f"{pred_tag} {alert.station_name}: 拥挤度 {alert.congestion_value:.1f} - {alert.message}"
        
        self.add_alert_message(message, level_tag, timestamp)
        
        self.alert_stations.add(alert.station_name)
        
        self.root.after(0, self.update_alert_display)
    
    def on_route_update(self, route_update: RouteUpdate):
        timestamp = datetime.now().strftime("%H:%M:%S")
        
        message = f"路线已更新! 原因: {route_update.reason}"
        self.add_alert_message(message, "warning", timestamp)
        
        if hasattr(self, 'current_recommendations') and self.current_recommendations:
            self.highlighted_path = route_update.new_path
            self.root.after(0, self.refresh_network_plot)
    
    def add_alert_message(self, message: str, level: str = "info", timestamp: str = None):
        if timestamp is None:
            timestamp = datetime.now().strftime("%H:%M:%S")
        
        self.alert_stream_text.config(state=tk.NORMAL)
        
        self.alert_stream_text.insert(tk.END, f"[{timestamp}] ", 'timestamp')
        self.alert_stream_text.insert(tk.END, f"{message}\n", level)
        
        self.alert_stream_text.see(tk.END)
        self.alert_stream_text.config(state=tk.DISABLED)
    
    def update_realtime_display(self):
        if self.realtime_congestion:
            count = len(self.realtime_congestion)
            self.data_count_label.config(text=f"📊 数据点: {self.realtime_update_counter} ({count}站点)")
        
        if self.realtime_update_counter % 10 == 0:
            self.update_alert_stats()
            
            if self.is_realtime_mode:
                current_tab = self.notebook.index(self.notebook.select())
                if current_tab == 0:
                    self.refresh_network_plot()
                elif current_tab == 1:
                    self.refresh_congestion_plot()
    
    def update_alert_display(self):
        if self.alert_system:
            active_alerts = self.alert_system.get_active_alerts()
            count = len(active_alerts)
            
            self.alert_count_label.config(text=f"⚠️ 当前预警: {count}")
            
            if count > 0:
                self.alert_count_label.config(foreground='#FF0000')
            else:
                self.alert_count_label.config(foreground='#FF6B6B')
        
        self.update_alert_stats()
    
    def update_alert_stats(self):
        self.alert_stats_text.config(state=tk.NORMAL)
        self.alert_stats_text.delete(1.0, tk.END)
        
        text = "="*40 + "\n"
        text += "预警系统状态\n"
        text += "="*40 + "\n\n"
        
        if self.alert_system:
            stats = self.alert_system.get_stats()
            
            text += f"实时模式: {'运行中' if stats['is_monitoring'] else '已停止'}\n"
            text += f"活跃预警数: {stats['active_alerts_count']}\n"
            text += f"历史预警数: {stats['alert_history_count']}\n"
            text += f"监控路线数: {stats['monitored_routes_count']}\n\n"
            
            text += f"阈值设置:\n"
            text += f"  警告: {stats['thresholds'].get('warning', 60)}%\n"
            text += f"  危险: {stats['thresholds'].get('danger', 75)}%\n"
            text += f"  严重: {stats['thresholds'].get('critical', 85)}%\n\n"
            
            text += f"总计预警: {stats['total_alerts_generated']}\n"
            text += f"路线更新: {stats['total_route_updates']}\n"
        
        else:
            text += "预警系统未初始化\n"
            text += "请启动实时模式\n"
        
        self.alert_stats_text.insert(tk.END, text)
        self.alert_stats_text.config(state=tk.DISABLED)
    
    def start_flash_animation(self):
        self.flash_state = True
        self._flash_alerts()
    
    def stop_flash_animation(self):
        if self.flash_timer_id:
            self.root.after_cancel(self.flash_timer_id)
            self.flash_timer_id = None
    
    def _flash_alerts(self):
        if not self.is_realtime_mode:
            return
        
        self.flash_state = not self.flash_state
        
        if self.alert_stations:
            current_tab = self.notebook.index(self.notebook.select())
            if current_tab == 0:
                self.refresh_network_plot()
            elif current_tab == 1:
                self.refresh_congestion_plot()
        
        self.flash_timer_id = self.root.after(500, self._flash_alerts)
    
    def refresh_network_plot(self):
        if self.G is None or self.G.number_of_nodes() == 0:
            self.status_label.config(text="警告: 网络数据未加载")
            return
        
        self.network_ax.clear()
        
        pos = {}
        for node in self.G.nodes():
            node_data = self.G.nodes[node]
            pos[node] = (node_data.get('x', np.random.uniform(0, 100)), 
                        node_data.get('y', np.random.uniform(0, 100)))
        
        node_colors = []
        node_sizes = []
        node_alphas = []
        
        for node in self.G.nodes():
            is_transfer = self.G.nodes[node].get('is_transfer', False)
            importance = self.G.nodes[node].get('importance', 5)
            
            if self.is_realtime_mode and node in self.realtime_congestion:
                congestion = self.realtime_congestion[node]
            elif self.congestion_df is not None:
                period_congestion = self.congestion_df[
                    (self.congestion_df["station_name"] == node) & 
                    (self.congestion_df["time_period"] == self.current_time_period)
                ]
                if not period_congestion.empty:
                    congestion = period_congestion.iloc[0]["congestion_index"]
                else:
                    congestion = 50.0
            else:
                congestion = 50.0
            
            is_alert = node in self.alert_stations
            
            if is_alert and self.flash_state:
                node_colors.append('#FF0000')
                node_sizes.append(500 + importance * 40)
                node_alphas.append(1.0)
            elif is_alert:
                node_colors.append('#FF4444')
                node_sizes.append(400 + importance * 35)
                node_alphas.append(0.7)
            elif congestion < 30:
                node_colors.append('#4ECDC4')
                node_sizes.append(100 + importance * 15)
                node_alphas.append(0.8)
            elif congestion < 60:
                node_colors.append('#45B7D1')
                node_sizes.append(150 + importance * 18)
                node_alphas.append(0.85)
            elif congestion < 80:
                node_colors.append('#FFA07A')
                node_sizes.append(200 + importance * 22)
                node_alphas.append(0.9)
            else:
                node_colors.append('#FF6B6B')
                node_sizes.append(300 + importance * 28)
                node_alphas.append(0.95)
        
        nx.draw_networkx_edges(self.G, pos, edge_color='#CCCCCC', 
                               alpha=0.4, ax=self.network_ax)
        
        for i, (node, (x, y)) in enumerate(pos.items()):
            self.network_ax.scatter([x], [y], 
                                    s=node_sizes[i], 
                                    c=node_colors[i],
                                    alpha=node_alphas[i],
                                    zorder=5,
                                    edgecolors='white',
                                    linewidths=1)
        
        if self.show_labels_var.get():
            label_font_size = 7 if self.G.number_of_nodes() > 100 else 9
            for node, (x, y) in pos.items():
                is_alert = node in self.alert_stations
                if is_alert:
                    self.network_ax.text(x, y, node, 
                                        fontsize=label_font_size + 1,
                                        font_family='Microsoft YaHei',
                                        fontweight='bold',
                                        color='#FF0000',
                                        ha='center', va='center',
                                        zorder=10)
                else:
                    self.network_ax.text(x, y, node, 
                                        fontsize=label_font_size,
                                        font_family='Microsoft YaHei',
                                        ha='center', va='center',
                                        zorder=10)
        
        if self.highlighted_path and len(self.highlighted_path) > 1:
            path_edges = []
            for i in range(len(self.highlighted_path) - 1):
                u, v = self.highlighted_path[i], self.highlighted_path[i + 1]
                if self.G.has_edge(u, v):
                    path_edges.append((u, v))
            
            if path_edges:
                nx.draw_networkx_edges(self.G, pos, edgelist=path_edges,
                                       edge_color='#FFD93D', width=5, 
                                       alpha=0.9, ax=self.network_ax)
            
            if self.highlighted_path:
                start_x, start_y = pos[self.highlighted_path[0]]
                self.network_ax.scatter([start_x], [start_y], s=600, 
                                        c='#00FF00', marker='*', zorder=15,
                                        edgecolors='white', linewidths=2)
                
                if len(self.highlighted_path) > 1:
                    end_x, end_y = pos[self.highlighted_path[-1]]
                    self.network_ax.scatter([end_x], [end_y], s=600, 
                                            c='#FF0000', marker='*', zorder=15,
                                            edgecolors='white', linewidths=2)
        
        title = "北京地铁网络图"
        if self.is_realtime_mode:
            title += " 【实时数据】"
            if self.alert_stations:
                title += f" (预警: {len(self.alert_stations)}个站点)"
        
        self.network_ax.set_title(title, fontsize=14, fontweight='bold')
        self.network_ax.axis('off')
        
        from matplotlib.lines import Line2D
        from matplotlib.patches import Patch
        
        legend_elements = [
            Patch(facecolor='#4ECDC4', label='畅通 (<30)'),
            Patch(facecolor='#45B7D1', label='舒适 (30-60)'),
            Patch(facecolor='#FFA07A', label='拥挤 (60-80)'),
            Patch(facecolor='#FF6B6B', label='非常拥挤 (>80)'),
            Patch(facecolor='#FF0000', label='⚠️ 预警站点'),
            Line2D([0], [0], color='#FFD93D', linewidth=4, label='推荐路径'),
            Line2D([0], [0], marker='*', color='w', markerfacecolor='#00FF00', 
                   markersize=12, label='起点'),
            Line2D([0], [0], marker='*', color='w', markerfacecolor='#FF0000', 
                   markersize=12, label='终点')
        ]
        
        self.network_ax.legend(handles=legend_elements, loc='upper right', 
                               ncol=2, fontsize=8)
        
        self.network_fig.tight_layout()
        self.network_canvas.draw()
    
    def refresh_congestion_plot(self):
        if self.G is None:
            self.status_label.config(text="警告: 网络数据未加载")
            return
        
        self.congestion_ax.clear()
        
        pos = {}
        for node in self.G.nodes():
            node_data = self.G.nodes[node]
            pos[node] = (node_data.get('x', np.random.uniform(0, 100)), 
                        node_data.get('y', np.random.uniform(0, 100)))
        
        node_colors = []
        node_sizes = []
        congestion_values = []
        
        for node in self.G.nodes():
            if self.is_realtime_mode and node in self.realtime_congestion:
                congestion = self.realtime_congestion[node]
            elif self.congestion_df is not None:
                period_congestion = self.congestion_df[
                    (self.congestion_df["station_name"] == node) & 
                    (self.congestion_df["time_period"] == self.current_time_period)
                ]
                if not period_congestion.empty:
                    congestion = period_congestion.iloc[0]["congestion_index"]
                else:
                    congestion = 50.0
            else:
                congestion = 50.0
            
            congestion_values.append(congestion)
            node_sizes.append(100 + congestion * 2)
            
            is_alert = node in self.alert_stations
            
            if is_alert and self.flash_state:
                node_colors.append('#FF0000')
            elif is_alert:
                node_colors.append('#FF4444')
            elif congestion < 30:
                node_colors.append('#4ECDC4')
            elif congestion < 60:
                node_colors.append('#45B7D1')
            elif congestion < 80:
                node_colors.append('#FFA07A')
            else:
                node_colors.append('#FF6B6B')
        
        nx.draw_networkx_edges(self.G, pos, edge_color='lightgray', 
                               alpha=0.3, ax=self.congestion_ax)
        
        for i, (node, (x, y)) in enumerate(pos.items()):
            self.congestion_ax.scatter([x], [y], 
                                        s=node_sizes[i], 
                                        c=node_colors[i],
                                        alpha=0.85,
                                        zorder=5,
                                        edgecolors='white',
                                        linewidths=1)
        
        if self.show_labels_var.get():
            label_font_size = 7 if self.G.number_of_nodes() > 100 else 9
            for node, (x, y) in pos.items():
                is_alert = node in self.alert_stations
                self.congestion_ax.text(x, y, node, 
                                        fontsize=label_font_size,
                                        font_family='Microsoft YaHei',
                                        fontweight='bold' if is_alert else 'normal',
                                        color='#FF0000' if is_alert else 'black',
                                        ha='center', va='center',
                                        zorder=10)
        
        title = f"拥挤度热力图 - {self.current_time_period}"
        if self.is_realtime_mode:
            title += " 【实时更新】"
        
        self.congestion_ax.set_title(title, fontsize=14, fontweight='bold')
        self.congestion_ax.axis('off')
        
        from matplotlib.patches import Patch
        
        legend_elements = [
            Patch(facecolor='#4ECDC4', label='畅通 (<30)'),
            Patch(facecolor='#45B7D1', label='舒适 (30-60)'),
            Patch(facecolor='#FFA07A', label='拥挤 (60-80)'),
            Patch(facecolor='#FF6B6B', label='非常拥挤 (>80)'),
            Patch(facecolor='#FF0000', label='⚠️ 预警站点')
        ]
        
        self.congestion_ax.legend(handles=legend_elements, loc='upper right')
        
        self.congestion_fig.tight_layout()
        self.congestion_canvas.draw()
    
    def show_active_alerts(self):
        if not self.alert_system:
            messagebox.showwarning("警告", "预警系统未启动")
            return
        
        alerts = self.alert_system.get_active_alerts()
        
        if not alerts:
            messagebox.showinfo("提示", "当前没有活跃预警")
            return
        
        window = tk.Toplevel(self.root)
        window.title("活跃预警列表")
        window.geometry("800x500")
        
        columns = ("时间", "站点", "等级", "类型", "拥挤度", "消息", "状态")
        tree = ttk.Treeview(window, columns=columns, show="headings", height=20)
        
        for col in columns:
            tree.heading(col, text=col)
            tree.column(col, width=100, anchor=tk.CENTER)
        
        tree.column("消息", width=200)
        
        for alert in alerts:
            status = "已确认" if alert.acknowledged else "未确认"
            tree.insert("", tk.END, values=(
                alert.created_time.strftime("%H:%M:%S"),
                alert.station_name,
                alert.alert_level.value,
                "预测" if alert.predicted else "实时",
                f"{alert.congestion_value:.1f}",
                alert.message[:30],
                status
            ))
        
        scrollbar = ttk.Scrollbar(window, orient=tk.VERTICAL, command=tree.yview)
        tree.configure(yscrollcommand=scrollbar.set)
        
        tree.pack(side=tk.LEFT, fill=tk.BOTH, expand=True, padx=10, pady=10)
        scrollbar.pack(side=tk.RIGHT, fill=tk.Y, pady=10)
    
    def show_alert_history(self):
        if not self.alert_system:
            messagebox.showwarning("警告", "预警系统未启动")
            return
        
        alerts = self.alert_system.get_alert_history(limit=50)
        
        if not alerts:
            messagebox.showinfo("提示", "暂无预警历史")
            return
        
        window = tk.Toplevel(self.root)
        window.title("预警历史记录")
        window.geometry("900x500")
        
        columns = ("时间", "站点", "等级", "类型", "拥挤度", "消息")
        tree = ttk.Treeview(window, columns=columns, show="headings", height=20)
        
        for col in columns:
            tree.heading(col, text=col)
            tree.column(col, width=100, anchor=tk.CENTER)
        
        tree.column("消息", width=300)
        
        for alert in alerts:
            tree.insert("", tk.END, values=(
                alert.created_time.strftime("%Y-%m-%d %H:%M:%S"),
                alert.station_name,
                alert.alert_level.value,
                "预测" if alert.predicted else "实时",
                f"{alert.congestion_value:.1f}",
                alert.message
            ))
        
        scrollbar = ttk.Scrollbar(window, orient=tk.VERTICAL, command=tree.yview)
        tree.configure(yscrollcommand=scrollbar.set)
        
        tree.pack(side=tk.LEFT, fill=tk.BOTH, expand=True, padx=10, pady=10)
        scrollbar.pack(side=tk.RIGHT, fill=tk.Y, pady=10)
    
    def check_high_risk_stations(self):
        if not self.prediction_manager:
            messagebox.showwarning("警告", "预测模型未初始化")
            return
        
        self.status_label.config(text="正在检测高风险站点...")
        self.root.update()
        
        threshold = float(self.alert_threshold_var.get())
        high_risk = self.prediction_manager.find_high_risk_stations(
            threshold=threshold,
            horizon_hours=3
        )
        
        if not high_risk:
            messagebox.showinfo("检测结果", "当前没有检测到高风险站点")
            self.status_label.config(text="检测完成，无高风险站点")
            return
        
        window = tk.Toplevel(self.root)
        window.title("高风险站点预测")
        window.geometry("800x400")
        
        text = "="*60 + "\n"
        text += "高风险站点预测报告\n"
        text += "="*60 + "\n\n"
        text += f"预警阈值: {threshold}%\n"
        text += f"预测范围: 未来3小时\n\n"
        text += f"检测到 {len(high_risk)} 个高风险站点:\n\n"
        
        for risk in high_risk[:15]:
            level = "严重" if risk["predicted_congestion"] >= 90 else "危险" if risk["predicted_congestion"] >= 80 else "警告"
            text += f"  ⚠️ {risk['station_name']}\n"
            text += f"     预测拥挤度: {risk['predicted_congestion']} ({level})\n"
            text += f"     预测时间: {risk['target_time'].strftime('%H:%M')}\n"
            text += f"     置信区间: [{risk['lower_bound']:.0f} - {risk['upper_bound']:.0f}]\n\n"
        
        text_widget = scrolledtext.ScrolledText(window, 
                                                 font=('Microsoft YaHei UI', 10),
                                                 wrap=tk.WORD)
        text_widget.pack(fill=tk.BOTH, expand=True, padx=10, pady=10)
        text_widget.insert(tk.END, text)
        text_widget.config(state=tk.DISABLED)
        
        self.status_label.config(text=f"检测完成，发现 {len(high_risk)} 个高风险站点")
    
    def acknowledge_all_alerts(self):
        if not self.alert_system:
            return
        
        active_alerts = self.alert_system.get_active_alerts()
        count = 0
        
        for alert in active_alerts:
            if self.alert_system.acknowledge_alert(alert.alert_id):
                count += 1
        
        if count > 0:
            messagebox.showinfo("确认完成", f"已确认 {count} 个预警")
            self.add_alert_message(f"用户确认了 {count} 个预警", "info")
        else:
            messagebox.showinfo("提示", "没有需要确认的活跃预警")
    
    def query_paths(self):
        start = self.start_station_var.get()
        end = self.end_station_var.get()
        period = self.path_period_var.get()
        
        if not start or not end:
            messagebox.showwarning("警告", "请选择起点和终点站")
            return
        
        if start == end:
            messagebox.showwarning("警告", "起点和终点站不能相同")
            return
        
        self.status_label.config(text=f"正在注入预测权重并查询路径: {start} -> {end}...")
        self.root.update()
        
        prediction_weights = {}
        
        if self.prediction_manager and self.is_realtime_mode:
            self.add_alert_message(f"[步骤1/4] 获取 {start} 到 {end} 路径的预测拥挤度...", "info")
            
            path_stations = self._get_path_stations(start, end, period)
            
            if path_stations:
                for station in path_stations:
                    target_time = datetime.now() + timedelta(hours=1)
                    prediction = self.prediction_manager.get_congestion_forecast(station, target_time)
                    
                    if prediction:
                        prediction_weights[station] = prediction.predicted_value
                        self.add_alert_message(f"  预测 {station}: {prediction.predicted_value:.1f}", "info")
                    else:
                        prediction_weights[station] = 50.0
        
        if self.path_recommender and prediction_weights:
            self.add_alert_message(f"[步骤2/4] 注入预测权重到路径推荐器...", "info")
            
            inject_stats = self.path_recommender.inject_prediction_weights(
                prediction_data=prediction_weights,
                period=period,
                merge_strategy="prediction_bias"
            )
            
            self.add_alert_message(f"  注入完成: 更新 {inject_stats['stations_updated']} 个站点权重", "info")
            
            self.add_alert_message(f"[步骤3/4] 注入权重到图结构...", "info")
            updated_nodes = self.path_recommender.inject_node_weights_to_graph(period)
            self.add_alert_message(f"  完成: 更新 {updated_nodes} 个节点和边权重", "info")
        
        self.add_alert_message(f"[步骤4/4] 计算路径推荐...", "info")
        
        if self.path_recommender:
            comparison = self.path_recommender.compare_paths(start, end, period)
            recommendations = self.path_recommender.recommend_paths(start, end, period)
            
            for item in self.comparison_tree.get_children():
                self.comparison_tree.delete(item)
            
            self.current_recommendations = recommendations.get("recommendations", [])
            
            if not comparison.empty:
                for _, row in comparison.iterrows():
                    self.comparison_tree.insert("", tk.END, values=tuple(row))
                
                if self.current_recommendations:
                    self.display_path_details(self.current_recommendations[0])
                    
                    best = self.current_recommendations[0]
                    path = best["result"]["path"]
                    
                    if self.path_recommender:
                        self.path_recommender.set_monitored_route(
                            start=start,
                            end=end,
                            path=path,
                            period=period
                        )
                    
                    if self.alert_system:
                        self.monitored_route_id = self.alert_system.monitor_route(
                            start=start,
                            end=end,
                            path=path,
                            period=period
                        )
                    
                    self.add_alert_message(f"路径查询完成！推荐路线: {best['label']}", "info")
                    self.status_label.config(text=f"路径查询完成: {start} -> {end}")
            else:
                self.status_label.config(text="未找到可用路径")
                self.add_alert_message("未找到可用路径", "warning")
    
    def _get_path_stations(self, start: str, end: str, period: str) -> List[str]:
        if not self.path_recommender:
            return []
        
        initial_recommendations = self.path_recommender.recommend_paths(start, end, period)
        
        if "error" in initial_recommendations:
            return []
        
        all_stations = set()
        for rec in initial_recommendations.get("recommendations", []):
            path = rec["result"]["path"]
            all_stations.update(path)
        
        return list(all_stations)
    
    def on_destroy(self):
        self.stop_realtime_mode()
        self.root.destroy()


def main():
    root = tk.Tk()
    app = RealTimeMetroApp(root)
    root.protocol("WM_DELETE_WINDOW", app.on_destroy)
    root.mainloop()


if __name__ == "__main__":
    main()
