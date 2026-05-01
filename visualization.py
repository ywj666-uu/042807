import tkinter as tk
from tkinter import ttk, messagebox, scrolledtext
import matplotlib.pyplot as plt
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg, NavigationToolbar2Tk
from matplotlib.figure import Figure
import networkx as nx
import pandas as pd
import numpy as np
import seaborn as sns
from typing import Dict, List, Optional
import os
import json

from config import LINES_CONFIG, TIME_PERIODS
from data_generator import MetroDataGenerator
from data_analyzer import MetroDataAnalyzer
from network_analyzer import MetroNetworkAnalyzer
from path_recommender import PathRecommender


class MetroVisualizationApp:
    def __init__(self, root):
        self.root = root
        self.root.title("城市脉搏 - 地铁通勤智能分析与可视化平台")
        self.root.geometry("1400x900")
        self.root.minsize(1200, 800)
        
        self.data_dir = "./data"
        self.ensure_data_exists()
        
        self.analyzer = None
        self.network_analyzer = None
        self.path_recommender = None
        self.stations_df = None
        self.congestion_df = None
        self.G = None
        
        self.current_time_period = "早高峰"
        self.highlighted_path = []
        
        self.init_modules()
        self.setup_styles()
        self.create_main_layout()
        
    def ensure_data_exists(self):
        if not os.path.exists(self.data_dir) or not os.path.exists(f"{self.data_dir}/stations.csv"):
            print("正在生成模拟数据...")
            generator = MetroDataGenerator()
            generator.save_all_data(self.data_dir)
    
    def init_modules(self):
        try:
            self.analyzer = MetroDataAnalyzer(self.data_dir)
            self.analyzer.clean_data()
            
            self.network_analyzer = MetroNetworkAnalyzer(self.data_dir)
            self.G = self.network_analyzer.G
            
            self.path_recommender = PathRecommender(self.data_dir)
            
            if self.analyzer.stations_df is not None:
                self.stations_df = self.analyzer.stations_df
            if self.analyzer.congestion_df is not None:
                self.congestion_df = self.analyzer.congestion_df
                
            print("所有模块初始化成功")
        except Exception as e:
            print(f"模块初始化错误: {e}")
            import traceback
            traceback.print_exc()
    
    def setup_styles(self):
        style = ttk.Style()
        style.theme_use('clam')
        
        style.configure('Title.TLabel', font=('Microsoft YaHei UI', 16, 'bold'))
        style.configure('Header.TLabel', font=('Microsoft YaHei UI', 12, 'bold'))
        style.configure('Info.TLabel', font=('Microsoft YaHei UI', 10))
        
        style.configure('Action.TButton', font=('Microsoft YaHei UI', 10, 'bold'), padding=5)
        
        style.configure('Notebook.Tab', 
                       font=('Microsoft YaHei UI', 11),
                       padding=[10, 5])
        
        style.configure('Treeview', 
                       font=('Microsoft YaHei UI', 9),
                       rowheight=25)
        style.configure('Treeview.Heading', 
                       font=('Microsoft YaHei UI', 9, 'bold'))
    
    def create_main_layout(self):
        main_frame = ttk.Frame(self.root, padding="10")
        main_frame.pack(fill=tk.BOTH, expand=True)
        
        title_label = ttk.Label(main_frame, text="🚇 城市脉搏 - 地铁通勤智能分析与可视化平台", 
                                style='Title.TLabel')
        title_label.pack(pady=(0, 10))
        
        self.notebook = ttk.Notebook(main_frame)
        self.notebook.pack(fill=tk.BOTH, expand=True)
        
        self.create_network_tab()
        self.create_congestion_tab()
        self.create_path_tab()
        self.create_analysis_tab()
        
        status_frame = ttk.Frame(main_frame)
        status_frame.pack(fill=tk.X, pady=(10, 0))
        
        self.status_label = ttk.Label(status_frame, text="就绪", style='Info.TLabel')
        self.status_label.pack(side=tk.LEFT)
    
    def create_network_tab(self):
        network_frame = ttk.Frame(self.notebook, padding="10")
        self.notebook.add(network_frame, text="🗺️ 地铁网络图")
        
        control_frame = ttk.LabelFrame(network_frame, text="网络图控制", padding="10")
        control_frame.pack(fill=tk.X, pady=(0, 10))
        
        ttk.Label(control_frame, text="显示选项:", style='Header.TLabel').pack(side=tk.LEFT, padx=(0, 10))
        
        self.show_labels_var = tk.BooleanVar(value=True)
        self.show_transfers_var = tk.BooleanVar(value=True)
        self.show_line_colors_var = tk.BooleanVar(value=True)
        
        ttk.Checkbutton(control_frame, text="显示站点标签", variable=self.show_labels_var,
                        command=self.refresh_network_plot).pack(side=tk.LEFT, padx=5)
        ttk.Checkbutton(control_frame, text="高亮换乘站", variable=self.show_transfers_var,
                        command=self.refresh_network_plot).pack(side=tk.LEFT, padx=5)
        ttk.Checkbutton(control_frame, text="按线路着色", variable=self.show_line_colors_var,
                        command=self.refresh_network_plot).pack(side=tk.LEFT, padx=5)
        
        ttk.Button(control_frame, text="刷新网络图", style='Action.TButton',
                  command=self.refresh_network_plot).pack(side=tk.RIGHT, padx=5)
        
        ttk.Button(control_frame, text="网络统计", style='Action.TButton',
                  command=self.show_network_stats).pack(side=tk.RIGHT, padx=5)
        
        plot_frame = ttk.Frame(network_frame)
        plot_frame.pack(fill=tk.BOTH, expand=True)
        
        self.network_fig = Figure(figsize=(12, 8), dpi=100)
        self.network_ax = self.network_fig.add_subplot(111)
        
        self.network_canvas = FigureCanvasTkAgg(self.network_fig, master=plot_frame)
        self.network_canvas.draw()
        
        toolbar = NavigationToolbar2Tk(self.network_canvas, plot_frame)
        toolbar.update()
        
        self.network_canvas.get_tk_widget().pack(fill=tk.BOTH, expand=True)
        
        self.refresh_network_plot()
    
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
        transfer_stations = []
        regular_stations = []
        
        for node in self.G.nodes():
            is_transfer = self.G.nodes[node].get('is_transfer', False)
            importance = self.G.nodes[node].get('importance', 5)
            
            if is_transfer:
                transfer_stations.append(node)
                node_colors.append('#FF6B6B')
                node_sizes.append(300 + importance * 30)
            else:
                regular_stations.append(node)
                node_colors.append('#4ECDC4')
                node_sizes.append(100 + importance * 15)
        
        edge_colors = []
        for u, v, data in self.G.edges(data=True):
            if self.show_line_colors_var.get():
                edge_colors.append(data.get('color', '#999999'))
            else:
                edge_colors.append('#999999')
        
        if self.highlighted_path and len(self.highlighted_path) > 1:
            path_edges = []
            for i in range(len(self.highlighted_path) - 1):
                u, v = self.highlighted_path[i], self.highlighted_path[i + 1]
                if self.G.has_edge(u, v):
                    path_edges.append((u, v))
            
            nx.draw_networkx_edges(self.G, pos, 
                                   edgelist=[(u, v) for u, v in self.G.edges() if (u, v) not in path_edges and (v, u) not in path_edges],
                                   edge_color='lightgray', alpha=0.3, ax=self.network_ax)
            
            nx.draw_networkx_edges(self.G, pos, edgelist=path_edges,
                                   edge_color='#FFD93D', width=4, ax=self.network_ax)
        else:
            nx.draw_networkx_edges(self.G, pos, edge_color=edge_colors, 
                                   alpha=0.6, ax=self.network_ax)
        
        if regular_stations:
            nx.draw_networkx_nodes(self.G, pos, nodelist=regular_stations,
                                   node_color='#4ECDC4', node_size=100, ax=self.network_ax)
        
        if transfer_stations and self.show_transfers_var.get():
            nx.draw_networkx_nodes(self.G, pos, nodelist=transfer_stations,
                                   node_color='#FF6B6B', node_size=300, ax=self.network_ax)
            nx.draw_networkx_nodes(self.G, pos, nodelist=transfer_stations,
                                   node_color='#FFFFFF', node_size=50, ax=self.network_ax)
        
        if self.highlighted_path:
            nx.draw_networkx_nodes(self.G, pos, nodelist=[self.highlighted_path[0]],
                                   node_color='#00FF00', node_size=400, ax=self.network_ax)
            if len(self.highlighted_path) > 1:
                nx.draw_networkx_nodes(self.G, pos, nodelist=[self.highlighted_path[-1]],
                                       node_color='#FF0000', node_size=400, ax=self.network_ax)
        
        if self.show_labels_var.get():
            label_font_size = 8 if self.G.number_of_nodes() > 100 else 10
            nx.draw_networkx_labels(self.G, pos, font_size=label_font_size, 
                                    font_family='Microsoft YaHei', ax=self.network_ax)
        
        self.network_ax.set_title("北京地铁网络图", fontsize=14, fontweight='bold')
        self.network_ax.axis('off')
        
        if self.show_transfers_var.get():
            from matplotlib.lines import Line2D
            legend_elements = [
                Line2D([0], [0], marker='o', color='w', label='普通站点',
                      markerfacecolor='#4ECDC4', markersize=10),
                Line2D([0], [0], marker='o', color='w', label='换乘站',
                      markerfacecolor='#FF6B6B', markersize=12)
            ]
            self.network_ax.legend(handles=legend_elements, loc='upper right')
        
        self.network_fig.tight_layout()
        self.network_canvas.draw()
        
        self.status_label.config(text=f"网络图已更新 - {self.G.number_of_nodes()} 个站点, {self.G.number_of_edges()} 条连接")
    
    def show_network_stats(self):
        if self.network_analyzer is None:
            messagebox.showwarning("警告", "网络分析器未初始化")
            return
        
        stats = self.network_analyzer.get_network_stats()
        
        stats_window = tk.Toplevel(self.root)
        stats_window.title("网络统计信息")
        stats_window.geometry("500x400")
        
        text_widget = scrolledtext.ScrolledText(stats_window, 
                                                 font=('Microsoft YaHei UI', 10),
                                                 wrap=tk.WORD)
        text_widget.pack(fill=tk.BOTH, expand=True, padx=10, pady=10)
        
        text = "="*50 + "\n"
        text += "地铁网络统计报告\n"
        text += "="*50 + "\n\n"
        
        text += "【基本信息】\n"
        text += f"  总站点数: {stats.get('total_nodes', 'N/A')}\n"
        text += f"  总连接数: {stats.get('total_edges', 'N/A')}\n"
        text += f"  网络密度: {stats.get('density', 'N/A')}\n"
        text += f"  平均度数: {stats.get('average_degree', 'N/A')}\n\n"
        
        text += "【连通性】\n"
        text += f"  是否连通: {'是' if stats.get('is_connected', False) else '否'}\n"
        text += f"  连通分量数: {stats.get('number_connected_components', 'N/A')}\n"
        
        if 'diameter' in stats:
            text += f"  网络直径: {stats.get('diameter', 'N/A')}\n"
        if 'average_shortest_path_length' in stats:
            text += f"  平均最短路径: {stats.get('average_shortest_path_length', 'N/A')}\n"
        
        text += "\n【关键站点 Top 10】\n"
        key_stations = self.network_analyzer.find_key_stations(10)
        if not key_stations.empty:
            for i, (_, station) in enumerate(key_stations.iterrows(), 1):
                text += f"  {i}. {station['station_name']} "
                text += f"(综合评分: {station['combined_score']:.4f})\n"
        
        text_widget.insert(tk.END, text)
        text_widget.config(state=tk.DISABLED)
    
    def create_congestion_tab(self):
        congestion_frame = ttk.Frame(self.notebook, padding="10")
        self.notebook.add(congestion_frame, text="📊 拥挤度热力图")
        
        control_frame = ttk.LabelFrame(congestion_frame, text="热力图控制", padding="10")
        control_frame.pack(fill=tk.X, pady=(0, 10))
        
        ttk.Label(control_frame, text="时段选择:", style='Header.TLabel').pack(side=tk.LEFT, padx=(0, 10))
        
        self.period_var = tk.StringVar(value="早高峰")
        period_combo = ttk.Combobox(control_frame, textvariable=self.period_var,
                                    values=list(TIME_PERIODS.keys()),
                                    state='readonly', width=15)
        period_combo.pack(side=tk.LEFT, padx=5)
        period_combo.bind('<<ComboboxSelected>>', lambda e: self.refresh_congestion_plot())
        
        ttk.Button(control_frame, text="显示热力图", style='Action.TButton',
                  command=self.refresh_congestion_plot).pack(side=tk.LEFT, padx=20)
        
        ttk.Button(control_frame, text="拥挤度排名", style='Action.TButton',
                  command=self.show_congestion_ranking).pack(side=tk.RIGHT, padx=5)
        
        ttk.Button(control_frame, text="时段对比", style='Action.TButton',
                  command=self.show_period_comparison).pack(side=tk.RIGHT, padx=5)
        
        plot_frame = ttk.Frame(congestion_frame)
        plot_frame.pack(fill=tk.BOTH, expand=True)
        
        self.congestion_fig = Figure(figsize=(12, 8), dpi=100)
        self.congestion_ax = self.congestion_fig.add_subplot(111)
        
        self.congestion_canvas = FigureCanvasTkAgg(self.congestion_fig, master=plot_frame)
        self.congestion_canvas.draw()
        
        toolbar = NavigationToolbar2Tk(self.congestion_canvas, plot_frame)
        toolbar.update()
        
        self.congestion_canvas.get_tk_widget().pack(fill=tk.BOTH, expand=True)
        
        self.refresh_congestion_plot()
    
    def refresh_congestion_plot(self):
        if self.congestion_df is None or self.G is None:
            self.status_label.config(text="警告: 拥挤度数据未加载")
            return
        
        period = self.period_var.get()
        self.current_time_period = period
        
        period_congestion = self.congestion_df[self.congestion_df["time_period"] == period]
        
        if len(period_congestion) == 0:
            self.status_label.config(text=f"警告: 没有 {period} 的拥挤度数据")
            return
        
        self.congestion_ax.clear()
        
        pos = {}
        for node in self.G.nodes():
            node_data = self.G.nodes[node]
            pos[node] = (node_data.get('x', np.random.uniform(0, 100)), 
                        node_data.get('y', np.random.uniform(0, 100)))
        
        congestion_dict = dict(zip(period_congestion["station_name"], 
                                   period_congestion["congestion_index"]))
        
        node_colors = []
        node_sizes = []
        for node in self.G.nodes():
            congestion = congestion_dict.get(node, 50.0)
            node_sizes.append(100 + congestion * 2)
            
            if congestion < 30:
                node_colors.append('#4ECDC4')
            elif congestion < 60:
                node_colors.append('#45B7D1')
            elif congestion < 80:
                node_colors.append('#FFA07A')
            else:
                node_colors.append('#FF6B6B')
        
        nx.draw_networkx_edges(self.G, pos, edge_color='lightgray', 
                               alpha=0.3, ax=self.congestion_ax)
        
        nodes = nx.draw_networkx_nodes(self.G, pos, node_color=node_colors, 
                                        node_size=node_sizes, ax=self.congestion_ax,
                                        cmap='RdYlGn_r')
        
        if self.show_labels_var.get():
            label_font_size = 8 if self.G.number_of_nodes() > 100 else 9
            nx.draw_networkx_labels(self.G, pos, font_size=label_font_size, 
                                    font_family='Microsoft YaHei', ax=self.congestion_ax)
        
        self.congestion_ax.set_title(f"北京地铁拥挤度热力图 - {period}", 
                                     fontsize=14, fontweight='bold')
        self.congestion_ax.axis('off')
        
        from matplotlib.patches import Patch
        legend_elements = [
            Patch(facecolor='#4ECDC4', label='畅通 (<30)'),
            Patch(facecolor='#45B7D1', label='舒适 (30-60)'),
            Patch(facecolor='#FFA07A', label='拥挤 (60-80)'),
            Patch(facecolor='#FF6B6B', label='非常拥挤 (>80)')
        ]
        self.congestion_ax.legend(handles=legend_elements, loc='upper right', title='拥挤度指数')
        
        self.congestion_fig.tight_layout()
        self.congestion_canvas.draw()
        
        avg_congestion = period_congestion["congestion_index"].mean()
        self.status_label.config(text=f"热力图已更新 - {period} 平均拥挤度: {avg_congestion:.1f}")
    
    def show_congestion_ranking(self):
        if self.congestion_df is None:
            messagebox.showwarning("警告", "拥挤度数据未加载")
            return
        
        period = self.period_var.get()
        period_congestion = self.congestion_df[self.congestion_df["time_period"] == period]
        
        if len(period_congestion) == 0:
            messagebox.showwarning("警告", f"没有 {period} 的数据")
            return
        
        sorted_congestion = period_congestion.sort_values("congestion_index", ascending=False)
        
        ranking_window = tk.Toplevel(self.root)
        ranking_window.title(f"拥挤度排名 - {period}")
        ranking_window.geometry("600x500")
        
        columns = ("排名", "站点", "拥挤度指数", "拥挤等级", "平均流量")
        tree = ttk.Treeview(ranking_window, columns=columns, show="headings", height=20)
        
        tree.heading("排名", text="排名")
        tree.heading("站点", text="站点")
        tree.heading("拥挤度指数", text="拥挤度指数")
        tree.heading("拥挤等级", text="拥挤等级")
        tree.heading("平均流量", text="平均流量")
        
        tree.column("排名", width=50, anchor=tk.CENTER)
        tree.column("站点", width=150, anchor=tk.W)
        tree.column("拥挤度指数", width=100, anchor=tk.CENTER)
        tree.column("拥挤等级", width=100, anchor=tk.CENTER)
        tree.column("平均流量", width=100, anchor=tk.CENTER)
        
        for i, (_, row) in enumerate(sorted_congestion.iterrows(), 1):
            tree.insert("", tk.END, values=(
                i,
                row["station_name"],
                f"{row['congestion_index']:.1f}",
                row["congestion_level"],
                int(row["avg_flow"])
            ))
        
        scrollbar = ttk.Scrollbar(ranking_window, orient=tk.VERTICAL, command=tree.yview)
        tree.configure(yscrollcommand=scrollbar.set)
        
        tree.pack(side=tk.LEFT, fill=tk.BOTH, expand=True, padx=10, pady=10)
        scrollbar.pack(side=tk.RIGHT, fill=tk.Y, pady=10)
    
    def show_period_comparison(self):
        if self.congestion_df is None:
            messagebox.showwarning("警告", "拥挤度数据未加载")
            return
        
        comparison_window = tk.Toplevel(self.root)
        comparison_window.title("各时段拥挤度对比")
        comparison_window.geometry("900x600")
        
        fig = Figure(figsize=(10, 6), dpi=100)
        
        ax1 = fig.add_subplot(221)
        ax2 = fig.add_subplot(222)
        ax3 = fig.add_subplot(212)
        
        periods = list(TIME_PERIODS.keys())
        avg_congestions = []
        
        for period in periods:
            period_data = self.congestion_df[self.congestion_df["time_period"] == period]
            avg_congestions.append(period_data["congestion_index"].mean())
        
        colors = ['#FF6B6B', '#45B7D1', '#FF4757', '#2ED573']
        bars = ax1.bar(periods, avg_congestions, color=colors, alpha=0.7)
        ax1.set_ylabel("平均拥挤度指数")
        ax1.set_title("各时段平均拥挤度对比")
        ax1.tick_params(axis='x', rotation=45)
        
        for bar in bars:
            height = bar.get_height()
            ax1.text(bar.get_x() + bar.get_width()/2., height,
                    f'{height:.1f}', ha='center', va='bottom')
        
        congestion_levels = ["畅通", "舒适", "拥挤", "非常拥挤"]
        level_counts = {}
        
        for period in periods:
            period_data = self.congestion_df[self.congestion_df["time_period"] == period]
            counts = period_data["congestion_level"].value_counts()
            level_counts[period] = {level: counts.get(level, 0) for level in congestion_levels}
        
        x = np.arange(len(congestion_levels))
        width = 0.2
        
        for i, period in enumerate(periods):
            values = [level_counts[period][level] for level in congestion_levels]
            ax2.bar(x + i*width, values, width, label=period, alpha=0.7)
        
        ax2.set_xlabel("拥挤等级")
        ax2.set_ylabel("站点数量")
        ax2.set_title("各时段拥挤等级分布")
        ax2.set_xticks(x + width*1.5)
        ax2.set_xticklabels(congestion_levels)
        ax2.legend()
        
        sample_stations = ["西直门", "国贸", "中关村", "朝阳门", "西单", "王府井"]
        sample_data = self.congestion_df[self.congestion_df["station_name"].isin(sample_stations)]
        
        pivot_data = sample_data.pivot(index="station_name", columns="time_period", 
                                        values="congestion_index")
        pivot_data = pivot_data.reindex(columns=periods)
        
        sns.heatmap(pivot_data, annot=True, cmap="RdYlGn_r", ax=ax3,
                   fmt=".1f", cbar_kws={'label': '拥挤度指数'})
        ax3.set_title("重点站点各时段拥挤度热力图")
        
        fig.tight_layout()
        
        canvas = FigureCanvasTkAgg(fig, master=comparison_window)
        canvas.draw()
        canvas.get_tk_widget().pack(fill=tk.BOTH, expand=True, padx=10, pady=10)
    
    def create_path_tab(self):
        path_frame = ttk.Frame(self.notebook, padding="10")
        self.notebook.add(path_frame, text="🛤️ 智能路径推荐")
        
        control_frame = ttk.LabelFrame(path_frame, text="路径查询", padding="10")
        control_frame.pack(fill=tk.X, pady=(0, 10))
        
        input_frame = ttk.Frame(control_frame)
        input_frame.pack(fill=tk.X)
        
        ttk.Label(input_frame, text="起点站:", style='Header.TLabel').grid(row=0, column=0, padx=5, pady=5)
        
        self.start_station_var = tk.StringVar()
        self.start_station_combo = ttk.Combobox(input_frame, textvariable=self.start_station_var,
                                                  width=20, state='readonly')
        self.start_station_combo.grid(row=0, column=1, padx=5, pady=5)
        
        ttk.Label(input_frame, text="终点站:", style='Header.TLabel').grid(row=0, column=2, padx=5, pady=5)
        
        self.end_station_var = tk.StringVar()
        self.end_station_combo = ttk.Combobox(input_frame, textvariable=self.end_station_var,
                                                width=20, state='readonly')
        self.end_station_combo.grid(row=0, column=3, padx=5, pady=5)
        
        ttk.Label(input_frame, text="出行时段:", style='Header.TLabel').grid(row=0, column=4, padx=5, pady=5)
        
        self.path_period_var = tk.StringVar(value="早高峰")
        path_period_combo = ttk.Combobox(input_frame, textvariable=self.path_period_var,
                                          values=list(TIME_PERIODS.keys()),
                                          state='readonly', width=12)
        path_period_combo.grid(row=0, column=5, padx=5, pady=5)
        
        ttk.Button(input_frame, text="查询路径", style='Action.TButton',
                  command=self.query_paths).grid(row=0, column=6, padx=20, pady=5)
        
        ttk.Button(input_frame, text="在图上显示", style='Action.TButton',
                  command=self.highlight_path_on_map).grid(row=0, column=7, padx=5, pady=5)
        
        self.populate_station_combos()
        
        result_frame = ttk.Frame(path_frame)
        result_frame.pack(fill=tk.BOTH, expand=True)
        
        comparison_frame = ttk.LabelFrame(result_frame, text="路线对比", padding="10")
        comparison_frame.pack(fill=tk.X, pady=(0, 10))
        
        columns = ("路线类型", "站点数", "总距离(km)", "预计时间(分钟)", 
                  "换乘次数", "平均拥挤度", "舒适度评分")
        self.comparison_tree = ttk.Treeview(comparison_frame, columns=columns, show="headings", height=4)
        
        for col in columns:
            self.comparison_tree.heading(col, text=col)
            self.comparison_tree.column(col, width=100, anchor=tk.CENTER)
        
        self.comparison_tree.pack(fill=tk.X)
        
        detail_frame = ttk.LabelFrame(result_frame, text="路线详情", padding="10")
        detail_frame.pack(fill=tk.BOTH, expand=True)
        
        self.path_detail_text = scrolledtext.ScrolledText(detail_frame, 
                                                           font=('Microsoft YaHei UI', 10),
                                                           wrap=tk.WORD)
        self.path_detail_text.pack(fill=tk.BOTH, expand=True)
        
        self.comparison_tree.bind('<<TreeviewSelect>>', self.on_path_select)
    
    def populate_station_combos(self):
        if self.path_recommender is None:
            return
        
        stations = sorted(self.path_recommender.get_all_stations())
        
        self.start_station_combo['values'] = stations
        self.end_station_combo['values'] = stations
        
        if stations:
            self.start_station_var.set(stations[0] if len(stations) > 0 else "")
            self.end_station_var.set(stations[-1] if len(stations) > 1 else "")
    
    def query_paths(self):
        if self.path_recommender is None:
            messagebox.showwarning("警告", "路径推荐器未初始化")
            return
        
        start_station = self.start_station_var.get()
        end_station = self.end_station_var.get()
        period = self.path_period_var.get()
        
        if not start_station or not end_station:
            messagebox.showwarning("警告", "请选择起点和终点站")
            return
        
        if start_station == end_station:
            messagebox.showwarning("警告", "起点和终点站不能相同")
            return
        
        self.status_label.config(text=f"正在查询路径: {start_station} -> {end_station}...")
        
        comparison = self.path_recommender.compare_paths(start_station, end_station, period)
        recommendations = self.path_recommender.recommend_paths(start_station, end_station, period)
        
        for item in self.comparison_tree.get_children():
            self.comparison_tree.delete(item)
        
        self.current_recommendations = recommendations.get("recommendations", [])
        
        if comparison.empty:
            self.status_label.config(text="未找到可用路径")
            return
        
        for _, row in comparison.iterrows():
            self.comparison_tree.insert("", tk.END, values=tuple(row))
        
        if self.current_recommendations:
            self.display_path_details(self.current_recommendations[0])
        
        self.status_label.config(text=f"路径查询完成: {start_station} -> {end_station}")
    
    def on_path_select(self, event):
        selection = self.comparison_tree.selection()
        if not selection:
            return
        
        index = self.comparison_tree.index(selection[0])
        
        if hasattr(self, 'current_recommendations') and index < len(self.current_recommendations):
            self.display_path_details(self.current_recommendations[index])
    
    def display_path_details(self, recommendation):
        self.path_detail_text.delete(1.0, tk.END)
        
        result = recommendation["result"]
        path = result["path"]
        
        text = f"{'='*60}\n"
        text += f"【{recommendation['label']}】- {recommendation['description']}\n"
        text += f"{'='*60}\n\n"
        
        text += "【基本信息】\n"
        text += f"  路线: {' -> '.join(path)}\n"
        text += f"  站点数: {result['stations_count']}\n"
        text += f"  总距离: {result['total_distance_km']} km\n"
        text += f"  预计时间: {result['total_time_min']} 分钟\n"
        text += f"  换乘次数: {result['transfers_count']}\n"
        text += f"  平均拥挤度: {result['avg_congestion']}\n"
        text += f"  舒适度评分: {result['comfort_score']}/10\n\n"
        
        text += "【详细路线】\n"
        for detail in result["path_details"]:
            if detail["type"] == "transfer":
                text += f"  [换乘] {detail['station']}: "
                text += f"{detail['from_line']} -> {detail['to_line']} "
                text += f"(换乘时间: {detail['transfer_time']}分钟)\n"
            else:
                text += f"  [乘车] {detail['from']} -> {detail['to']} "
                text += f"({detail['line']}, {detail['distance']}km, {detail['travel_time']}分钟)\n"
        
        if result["comfort_score"] >= 8:
            comfort_msg = "🌟 非常舒适的路线，推荐优先选择！"
        elif result["comfort_score"] >= 6:
            comfort_msg = "✨ 较为舒适的路线，可以考虑。"
        elif result["comfort_score"] >= 4:
            comfort_msg = "⚠️ 舒适度一般，建议避开高峰时段。"
        else:
            comfort_msg = "❌ 舒适度较差，如非必要请选择其他路线。"
        
        text += f"\n【舒适度评价】\n  {comfort_msg}\n"
        
        self.path_detail_text.insert(tk.END, text)
    
    def highlight_path_on_map(self):
        if not hasattr(self, 'current_recommendations') or not self.current_recommendations:
            messagebox.showwarning("警告", "请先查询路径")
            return
        
        selection = self.comparison_tree.selection()
        if selection:
            index = self.comparison_tree.index(selection[0])
            if index < len(self.current_recommendations):
                path = self.current_recommendations[index]["result"]["path"]
                self.highlighted_path = path
                self.notebook.select(0)
                self.refresh_network_plot()
                self.status_label.config(text=f"已在网络图上高亮显示路径")
    
    def create_analysis_tab(self):
        analysis_frame = ttk.Frame(self.notebook, padding="10")
        self.notebook.add(analysis_frame, text="📈 数据分析报告")
        
        button_frame = ttk.Frame(analysis_frame)
        button_frame.pack(fill=tk.X, pady=(0, 10))
        
        ttk.Button(button_frame, text="生成完整报告", style='Action.TButton',
                  command=self.generate_full_report).pack(side=tk.LEFT, padx=5)
        
        ttk.Button(button_frame, text="客流统计分析", style='Action.TButton',
                  command=self.show_flow_analysis).pack(side=tk.LEFT, padx=5)
        
        ttk.Button(button_frame, text="关键站点分析", style='Action.TButton',
                  command=self.show_key_stations).pack(side=tk.LEFT, padx=5)
        
        ttk.Button(button_frame, text="换乘站分析", style='Action.TButton',
                  command=self.show_transfer_analysis).pack(side=tk.LEFT, padx=5)
        
        ttk.Button(button_frame, text="保存所有报告", style='Action.TButton',
                  command=self.save_all_reports).pack(side=tk.RIGHT, padx=5)
        
        self.analysis_notebook = ttk.Notebook(analysis_frame)
        self.analysis_notebook.pack(fill=tk.BOTH, expand=True)
        
        summary_frame = ttk.Frame(self.analysis_notebook, padding="10")
        self.analysis_notebook.add(summary_frame, text="📋 总览")
        
        self.summary_text = scrolledtext.ScrolledText(summary_frame, 
                                                       font=('Microsoft YaHei UI', 10),
                                                       wrap=tk.WORD)
        self.summary_text.pack(fill=tk.BOTH, expand=True)
        
        plot_frame = ttk.Frame(self.analysis_notebook, padding="10")
        self.analysis_notebook.add(plot_frame, text="📊 分析图表")
        
        self.analysis_fig = Figure(figsize=(12, 8), dpi=100)
        self.analysis_canvas = FigureCanvasTkAgg(self.analysis_fig, master=plot_frame)
        self.analysis_canvas.draw()
        
        toolbar = NavigationToolbar2Tk(self.analysis_canvas, plot_frame)
        toolbar.update()
        
        self.analysis_canvas.get_tk_widget().pack(fill=tk.BOTH, expand=True)
        
        self.show_initial_summary()
    
    def show_initial_summary(self):
        text = "="*70 + "\n"
        text += "城市脉搏 - 地铁通勤智能分析平台\n"
        text += "="*70 + "\n\n"
        
        if self.analyzer and self.analyzer.stations_df is not None:
            text += "【数据概览】\n"
            text += f"  站点总数: {len(self.analyzer.stations_df)}\n"
            
            transfer_count = len(self.analyzer.stations_df[self.analyzer.stations_df["is_transfer"]])
            text += f"  换乘站数: {transfer_count}\n"
            
            if self.analyzer.connections_df is not None:
                text += f"  线路连接数: {len(self.analyzer.connections_df)}\n"
            
            if self.analyzer.passenger_flow_df is not None:
                text += f"  客流记录数: {len(self.analyzer.passenger_flow_df)}\n"
            
            text += "\n【可用功能】\n"
            text += "  • 地铁网络图可视化\n"
            text += "  • 拥挤度热力图分析\n"
            text += "  • 智能路径推荐（最短/最快/最舒适）\n"
            text += "  • 详细数据分析报告\n"
            text += "  • 关键站点识别\n"
            text += "  • 换乘站便捷度分析\n\n"
            
            text += "请点击上方按钮开始分析...\n"
        
        self.summary_text.insert(tk.END, text)
        self.summary_text.config(state=tk.DISABLED)
    
    def generate_full_report(self):
        if self.analyzer is None:
            messagebox.showwarning("警告", "数据分析器未初始化")
            return
        
        self.status_label.config(text="正在生成完整分析报告...")
        
        summary = self.analyzer.generate_summary_report()
        
        self.summary_text.config(state=tk.NORMAL)
        self.summary_text.delete(1.0, tk.END)
        
        text = "="*70 + "\n"
        text += "城市脉搏 - 地铁通勤智能分析完整报告\n"
        text += "="*70 + "\n\n"
        
        text += "【基本信息】\n"
        text += f"  总站点数: {summary.get('total_stations', 'N/A')}\n"
        text += f"  换乘站数: {summary.get('transfer_stations', 'N/A')}\n\n"
        
        peak_analysis = summary.get('peak_hour_analysis', {})
        if peak_analysis:
            text += "【高峰时段分析】\n"
            text += f"  最繁忙时段: {peak_analysis.get('busiest_period', 'N/A')}\n"
            text += f"  最安静时段: {peak_analysis.get('quietest_period', 'N/A')}\n\n"
            
            period_comparison = peak_analysis.get('period_comparison', {})
            if period_comparison:
                text += "  各时段客流对比:\n"
                for period, stats in period_comparison.items():
                    text += f"    {period}: 平均流量 {stats.get('total_flow_mean', 'N/A')}\n"
                text += "\n"
        
        weekday_analysis = summary.get('weekday_vs_weekend', {})
        if weekday_analysis:
            text += "【工作日 vs 周末对比】\n"
            weekday = weekday_analysis.get('weekday', {})
            weekend = weekday_analysis.get('weekend', {})
            
            text += f"  工作日平均流量: {weekday.get('total_flow_mean', 'N/A')}\n"
            text += f"  周末平均流量: {weekend.get('total_flow_mean', 'N/A')}\n"
            if 'weekend_ratio' in weekday_analysis:
                text += f"  周末/工作日流量比: {weekday_analysis['weekend_ratio']}\n"
            text += "\n"
        
        transfer_analysis = summary.get('transfer_station_analysis', {})
        if transfer_analysis:
            text += "【换乘站分析】\n"
            text += f"  换乘站数量: {transfer_analysis.get('transfer_stations_count', 'N/A')}\n"
            text += f"  非换乘站数量: {transfer_analysis.get('non_transfer_stations_count', 'N/A')}\n"
            text += f"  换乘站平均拥挤度: {transfer_analysis.get('avg_transfer_congestion', 'N/A')}\n"
            text += f"  非换乘站平均拥挤度: {transfer_analysis.get('avg_non_transfer_congestion', 'N/A')}\n"
            text += f"  换乘站平均便捷度: {transfer_analysis.get('avg_transfer_convenience', 'N/A')}/10\n\n"
            
            convenient = transfer_analysis.get('most_convenient_transfers', [])
            if convenient:
                text += "  最便捷换乘站 Top 5:\n"
                for i, station in enumerate(convenient, 1):
                    text += f"    {i}. {station['station_name']} "
                    text += f"(便捷度: {station['convenience_score']}, 线路数: {station['line_count']})\n"
                text += "\n"
        
        top_stations = summary.get('top_10_busiest_stations', [])
        if top_stations:
            text += "【最繁忙站点 Top 10】\n"
            for i, station in enumerate(top_stations, 1):
                text += f"  {i}. {station['station_name']} - 平均流量: {station['avg_flow']:.0f}\n"
            text += "\n"
        
        morning_congested = summary.get('morning_peak_top_10_congested', [])
        if morning_congested:
            text += "【早高峰最拥挤站点 Top 10】\n"
            for i, station in enumerate(morning_congested, 1):
                text += f"  {i}. {station['station_name']} - 平均拥挤度: {station['avg_congestion']:.1f}\n"
        
        self.summary_text.insert(tk.END, text)
        self.summary_text.config(state=tk.DISABLED)
        
        self.status_label.config(text="完整分析报告已生成")
    
    def show_flow_analysis(self):
        if self.analyzer is None or self.analyzer.passenger_flow_df is None:
            messagebox.showwarning("警告", "客流数据未加载")
            return
        
        self.analysis_fig.clear()
        
        ax1 = self.analysis_fig.add_subplot(221)
        ax2 = self.analysis_fig.add_subplot(222)
        ax3 = self.analysis_fig.add_subplot(212)
        
        period_stats = self.analyzer.passenger_flow_df.groupby("time_period")["total_flow"].agg(
            ["mean", "median", "std"]
        ).round(0)
        
        periods = list(TIME_PERIODS.keys())
        means = [period_stats.loc[p]["mean"] if p in period_stats.index else 0 for p in periods]
        
        colors = ['#FF6B6B', '#45B7D1', '#FF4757', '#2ED573']
        bars = ax1.bar(periods, means, color=colors, alpha=0.7)
        ax1.set_ylabel("平均客流量")
        ax1.set_title("各时段平均客流量")
        ax1.tick_params(axis='x', rotation=45)
        
        for bar in bars:
            height = bar.get_height()
            ax1.text(bar.get_x() + bar.get_width()/2., height,
                    f'{int(height)}', ha='center', va='bottom')
        
        weekday_data = self.analyzer.passenger_flow_df[~self.analyzer.passenger_flow_df["is_weekend"]]
        weekend_data = self.analyzer.passenger_flow_df[self.analyzer.passenger_flow_df["is_weekend"]]
        
        weekday_by_period = weekday_data.groupby("time_period")["total_flow"].mean()
        weekend_by_period = weekend_data.groupby("time_period")["total_flow"].mean()
        
        x = np.arange(len(periods))
        width = 0.35
        
        ax2.bar(x - width/2, 
               [weekday_by_period.get(p, 0) for p in periods], 
               width, label='工作日', alpha=0.7)
        ax2.bar(x + width/2, 
               [weekend_by_period.get(p, 0) for p in periods], 
               width, label='周末', alpha=0.7)
        
        ax2.set_xlabel("时段")
        ax2.set_ylabel("平均客流量")
        ax2.set_title("工作日 vs 周末 客流量对比")
        ax2.set_xticks(x)
        ax2.set_xticklabels(periods)
        ax2.legend()
        
        top_stations = self.analyzer.get_top_stations_by_flow(15)
        if not top_stations.empty:
            stations = top_stations["station_name"].tolist()
            flows = top_stations["avg_flow"].tolist()
            
            y_pos = np.arange(len(stations))
            ax3.barh(y_pos, flows, color='#45B7D1', alpha=0.7)
            ax3.set_yticks(y_pos)
            ax3.set_yticklabels(stations)
            ax3.invert_yaxis()
            ax3.set_xlabel("平均客流量")
            ax3.set_title("最繁忙站点 Top 15")
        
        self.analysis_fig.tight_layout()
        self.analysis_canvas.draw()
        
        self.analysis_notebook.select(1)
        self.status_label.config(text="客流统计分析图表已生成")
    
    def show_key_stations(self):
        if self.network_analyzer is None:
            messagebox.showwarning("警告", "网络分析器未初始化")
            return
        
        key_stations = self.network_analyzer.find_key_stations(20)
        
        if key_stations.empty:
            messagebox.showwarning("警告", "无法获取关键站点数据")
            return
        
        self.analysis_fig.clear()
        
        ax1 = self.analysis_fig.add_subplot(121)
        ax2 = self.analysis_fig.add_subplot(122)
        
        stations = key_stations["station_name"].tolist()
        scores = key_stations["combined_score"].tolist()
        
        y_pos = np.arange(len(stations[:15]))
        ax1.barh(y_pos, scores[:15], color='#FF6B6B', alpha=0.7)
        ax1.set_yticks(y_pos)
        ax1.set_yticklabels(stations[:15])
        ax1.invert_yaxis()
        ax1.set_xlabel("综合中心性评分")
        ax1.set_title("关键站点 Top 15 (综合中心性)")
        
        measures = ["degree_centrality", "betweenness_centrality", "closeness_centrality"]
        measure_labels = ["度数中心性", "介数中心性", "接近中心性"]
        
        x = np.arange(len(stations[:10]))
        width = 0.25
        
        for i, (measure, label) in enumerate(zip(measures, measure_labels)):
            values = key_stations[measure].tolist()[:10]
            ax2.bar(x + i*width, values, width, label=label, alpha=0.7)
        
        ax2.set_xlabel("站点")
        ax2.set_ylabel("中心性值")
        ax2.set_title("关键站点中心性指标对比")
        ax2.set_xticks(x + width)
        ax2.set_xticklabels(stations[:10], rotation=45, ha='right')
        ax2.legend()
        
        self.analysis_fig.tight_layout()
        self.analysis_canvas.draw()
        
        self.analysis_notebook.select(1)
        self.status_label.config(text="关键站点分析图表已生成")
    
    def show_transfer_analysis(self):
        if self.analyzer is None:
            messagebox.showwarning("警告", "数据分析器未初始化")
            return
        
        transfer_analysis = self.analyzer.analyze_transfer_stations()
        
        if not transfer_analysis:
            messagebox.showwarning("警告", "无法获取换乘站分析数据")
            return
        
        self.analysis_fig.clear()
        
        ax1 = self.analysis_fig.add_subplot(221)
        ax2 = self.analysis_fig.add_subplot(222)
        ax3 = self.analysis_fig.add_subplot(212)
        
        transfer_count = transfer_analysis.get("transfer_stations_count", 0)
        non_transfer_count = transfer_analysis.get("non_transfer_stations_count", 0)
        
        labels = ['换乘站', '非换乘站']
        sizes = [transfer_count, non_transfer_count]
        colors = ['#FF6B6B', '#45B7D1']
        explode = (0.1, 0)
        
        ax1.pie(sizes, explode=explode, labels=labels, colors=colors,
               autopct='%1.1f%%', shadow=True, startangle=90)
        ax1.set_title("站点类型分布")
        ax1.axis('equal')
        
        categories = ['换乘站', '非换乘站']
        congestion_values = [
            transfer_analysis.get("avg_transfer_congestion", 0),
            transfer_analysis.get("avg_non_transfer_congestion", 0)
        ]
        
        bars = ax2.bar(categories, congestion_values, color=['#FF6B6B', '#45B7D1'], alpha=0.7)
        ax2.set_ylabel("平均拥挤度指数")
        ax2.set_title("换乘站 vs 非换乘站 拥挤度对比")
        
        for bar in bars:
            height = bar.get_height()
            ax2.text(bar.get_x() + bar.get_width()/2., height,
                    f'{height:.1f}', ha='center', va='bottom')
        
        convenient = transfer_analysis.get("most_convenient_transfers", [])
        if convenient:
            stations = [s["station_name"] for s in convenient]
            scores = [s["convenience_score"] for s in convenient]
            line_counts = [s["line_count"] for s in convenient]
            
            x = np.arange(len(stations))
            width = 0.35
            
            ax3.bar(x - width/2, scores, width, label='便捷度评分', color='#2ED573', alpha=0.7)
            ax3_twin = ax3.twinx()
            ax3_twin.bar(x + width/2, line_counts, width, label='线路数', color='#FFA502', alpha=0.7)
            
            ax3.set_xlabel("换乘站")
            ax3.set_ylabel("便捷度评分")
            ax3_twin.set_ylabel("可换乘线路数")
            ax3.set_title("最便捷换乘站分析")
            ax3.set_xticks(x)
            ax3.set_xticklabels(stations, rotation=45)
            
            lines1, labels1 = ax3.get_legend_handles_labels()
            lines2, labels2 = ax3_twin.get_legend_handles_labels()
            ax3.legend(lines1 + lines2, labels1 + labels2, loc='upper right')
        
        self.analysis_fig.tight_layout()
        self.analysis_canvas.draw()
        
        self.analysis_notebook.select(1)
        self.status_label.config(text="换乘站分析图表已生成")
    
    def save_all_reports(self):
        if self.analyzer is None:
            messagebox.showwarning("警告", "数据分析器未初始化")
            return
        
        try:
            self.analyzer.save_analysis_results()
            
            if self.network_analyzer:
                self.network_analyzer.save_network_analysis()
            
            messagebox.showinfo("成功", "所有报告已保存到 analysis_results 和 network_results 目录")
            self.status_label.config(text="所有报告已保存")
            
        except Exception as e:
            messagebox.showerror("错误", f"保存报告时出错: {e}")


def main():
    root = tk.Tk()
    app = MetroVisualizationApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()
