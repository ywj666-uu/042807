#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
城市脉搏 - 地铁通勤智能分析与可视化平台
============================================
基于Python的地铁通勤智能分析平台，提供数据生成、分析、网络拓扑、
路径推荐和可视化功能。

【升级特性】
1. 实时数据流 - 模拟API实时数据推送
2. Prophet预测 - 时间序列拥挤度预测
3. 动态预警系统 - 阈值触发+自动路径重算
4. 增强可视化 - 预警闪烁+实时更新

主要功能：
1. 数据生成 - 模拟地铁站点、线路、客流数据
2. 数据分析 - 拥挤度、换乘便捷度、高峰时段分析
3. 网络分析 - 拓扑结构、连通性、关键站点识别
4. 路径推荐 - 最短路径、最快路径、最舒适路径
5. 实时模式 - 数据流+预测+预警的完整闭环
"""

import sys
import os


def check_dependencies():
    required_packages = [
        'pandas',
        'numpy',
        'networkx',
        'matplotlib',
        'seaborn'
    ]
    
    optional_packages = [
        'prophet'
    ]
    
    missing_packages = []
    for package in required_packages:
        try:
            __import__(package)
        except ImportError:
            missing_packages.append(package)
    
    missing_optional = []
    for package in optional_packages:
        try:
            __import__(package)
        except ImportError:
            missing_optional.append(package)
    
    if missing_packages:
        print("="*60)
        print("缺少必要的Python包！")
        print("="*60)
        print("\n请运行以下命令安装缺失的包：")
        print(f"\npip install {' '.join(missing_packages)}")
        print("\n或者安装所有依赖（包括可选的Prophet）：")
        print("pip install pandas numpy networkx matplotlib seaborn prophet")
        print("="*60)
        return False
    
    if missing_optional:
        print(f"\n[提示] 可选包未安装: {', '.join(missing_optional)}")
        print("[提示] 安装Prophet可获得更准确的预测功能: pip install prophet\n")
    
    return True


def print_banner():
    banner = """
╔══════════════════════════════════════════════════════════════╗
║                                                                  ║
║      🚇 城市脉搏 - 地铁通勤智能分析与可视化平台 🚇            ║
║                                                                  ║
║         ═══════════════════════════════════════════            ║
║         【升级版本】实时数据流 + 预测模型 + 动态预警           ║
║         ═══════════════════════════════════════════            ║
║                                                                  ║
╠══════════════════════════════════════════════════════════════╣
║                                                                  ║
║   核心模块：                                                    ║
║   ├── 数据生成模块 (data_generator.py)                         ║
║   ├── 数据分析模块 (data_analyzer.py)                           ║
║   ├── 网络分析模块 (network_analyzer.py)                        ║
║   ├── 路径推荐模块 (path_recommender.py)                        ║
║   ├── 实时数据流 (realtime_data_stream.py) 【新增】            ║
║   ├── 预测模型 (prediction_model.py)     【新增】              ║
║   ├── 预警系统 (alert_system.py)         【新增】              ║
║   └── 实时可视化 (realtime_visualization.py) 【新增】          ║
║                                                                  ║
╚══════════════════════════════════════════════════════════════╝
"""
    print(banner)


def generate_data():
    print("\n[1/2] 正在生成模拟数据...")
    print("-"*50)
    
    from data_generator import MetroDataGenerator
    
    generator = MetroDataGenerator()
    data = generator.save_all_data()
    
    print("\n数据生成完成！")
    print(f"  站点数: {len(data['stations'])}")
    print(f"  连接数: {len(data['connections'])}")
    print(f"  客流记录数: {len(data['passenger_flow'])}")
    print(f"  拥挤度记录数: {len(data['congestion'])}")
    print(f"  换乘便捷度记录数: {len(data['convenience'])}")
    
    return data


def run_analysis():
    print("\n[2/2] 正在执行数据分析...")
    print("-"*50)
    
    from data_analyzer import MetroDataAnalyzer
    from network_analyzer import MetroNetworkAnalyzer
    
    analyzer = MetroDataAnalyzer()
    analyzer.clean_data()
    
    network_analyzer = MetroNetworkAnalyzer()
    
    print("\n【网络统计】")
    stats = network_analyzer.get_network_stats()
    for key, value in stats.items():
        print(f"  {key}: {value}")
    
    print("\n【关键站点 Top 10】")
    key_stations = network_analyzer.find_key_stations(10)
    for i, (_, station) in enumerate(key_stations.iterrows(), 1):
        print(f"  {i}. {station['station_name']} - 综合评分: {station['combined_score']:.4f}")
    
    print("\n【高峰时段分析】")
    peak_analysis = analyzer.analyze_peak_hours()
    print(f"  最繁忙时段: {peak_analysis.get('busiest_period', 'N/A')}")
    print(f"  最安静时段: {peak_analysis.get('quietest_period', 'N/A')}")
    
    print("\n【换乘站分析】")
    transfer_analysis = analyzer.analyze_transfer_stations()
    print(f"  换乘站数量: {transfer_analysis.get('transfer_stations_count', 'N/A')}")
    print(f"  换乘站平均拥挤度: {transfer_analysis.get('avg_transfer_congestion', 'N/A')}")
    print(f"  非换乘站平均拥挤度: {transfer_analysis.get('avg_non_transfer_congestion', 'N/A')}")
    
    analyzer.save_analysis_results()
    network_analyzer.save_network_analysis()
    
    print("\n分析结果已保存！")


def demo_realtime_system():
    print("\n[实时模式演示] 实时数据流 + 预测模型 + 预警系统")
    print("-"*60)
    
    print("\n正在初始化实时系统组件...")
    
    from realtime_data_stream import RealTimeDataStream
    from prediction_model import PredictionManager, PROPHET_AVAILABLE
    from alert_system import AlertSystem, AlertLevel
    
    print(f"\nProphet可用: {'是' if PROPHET_AVAILABLE else '否 (使用备用预测方法)'}")
    
    print("\n1. 启动实时数据流 (更新间隔: 2秒)")
    stream = RealTimeDataStream(update_interval=2)
    
    print("\n2. 训练预测模型...")
    predictor = PredictionManager()
    predictor.train_all_stations(["西直门", "国贸", "中关村", "朝阳门", "西单"])
    
    print("\n3. 初始化预警系统 (阈值: 警告=60%, 危险=75%, 严重=85%)")
    alert_system = AlertSystem(
        data_stream=stream,
        prediction_manager=predictor
    )
    alert_system.set_thresholds(warning=60, danger=75, critical=85)
    
    def on_alert(alert):
        level_emoji = {
            AlertLevel.INFO: "ℹ️",
            AlertLevel.WARNING: "⚠️",
            AlertLevel.DANGER: "🔴",
            AlertLevel.CRITICAL: "🚨"
        }
        pred_tag = "[预测]" if alert.predicted else "[实时]"
        print(f"  {level_emoji.get(alert.alert_level, '')} {pred_tag} {alert.message}")
    
    alert_system.subscribe_alerts(on_alert)
    
    print("\n4. 启动实时监控... (运行10秒)")
    print("-"*60)
    
    stream.start()
    alert_system.start_monitoring()
    
    try:
        for i in range(5):
            print(f"\n[第 {i+1} 秒] 系统运行中...")
            
            if i == 2:
                print("\n  [高风险检测] 预测未来3小时高风险站点:")
                high_risk = predictor.find_high_risk_stations(threshold=70, horizon_hours=3)
                if high_risk:
                    for risk in high_risk[:5]:
                        print(f"    ⚠️ {risk['station_name']}: 预测拥挤度 {risk['predicted_congestion']}")
                else:
                    print("    暂无高风险站点")
            
            if i == 4:
                print("\n  [系统状态]")
                stats = alert_system.get_stats()
                print(f"    活跃预警数: {stats['active_alerts_count']}")
                print(f"    历史预警数: {stats['alert_history_count']}")
                print(f"    总预警数: {stats['total_alerts_generated']}")
            
            import time
            time.sleep(2)
    
    except KeyboardInterrupt:
        print("\n用户中断")
    finally:
        print("\n5. 停止系统...")
        alert_system.stop_monitoring()
        stream.stop()
    
    print("\n" + "-"*60)
    print("实时模式演示完成！")
    print("-"*60)


def demo_path_recommendation():
    print("\n[路径推荐演示]")
    print("-"*50)
    
    from path_recommender import PathRecommender
    
    recommender = PathRecommender()
    
    test_routes = [
        ("西直门", "国贸", "早高峰"),
        ("中关村", "朝阳门", "晚高峰"),
    ]
    
    for station_from, station_to, period in test_routes:
        print(f"\n路径查询: {station_from} -> {station_to} ({period})")
        
        comparison = recommender.compare_paths(station_from, station_to, period)
        
        if not comparison.empty:
            print("\n路线对比:")
            print(comparison.to_string(index=False))
            
            recommendations = recommender.recommend_paths(station_from, station_to, period)
            
            if "error" not in recommendations and recommendations["recommendations"]:
                best = recommendations["recommendations"][0]
                print(f"\n推荐路线: {best['label']}")
                print(f"路线: {' -> '.join(best['result']['path'])}")
                print(f"舒适度评分: {best['result']['comfort_score']}/10")


def launch_gui(mode: str = "standard"):
    print(f"\n正在启动{'实时增强版' if mode == 'realtime' else '标准'}可视化界面...")
    print("-"*50)
    
    import tkinter as tk
    
    if mode == "realtime":
        from realtime_visualization import RealTimeMetroApp
        root = tk.Tk()
        app = RealTimeMetroApp(root)
        root.protocol("WM_DELETE_WINDOW", app.on_destroy)
    else:
        from visualization import MetroVisualizationApp
        root = tk.Tk()
        app = MetroVisualizationApp(root)
    
    print("可视化界面已启动！")
    root.mainloop()


def main():
    print_banner()
    
    if not check_dependencies():
        sys.exit(1)
    
    print("\n请选择运行模式：")
    print("="*60)
    print("  【标准模式】")
    print("  1. 完整流程（数据生成 + 数据分析 + GUI启动）")
    print("  2. 仅数据生成")
    print("  3. 仅数据分析（需要已存在数据）")
    print("  4. 仅启动标准可视化界面（需要已存在数据）")
    print("  5. 路径推荐演示")
    print("")
    print("  【实时增强模式】 🌟 新增 🌟")
    print("  6. 实时模式演示（数据流+预测+预警）")
    print("  7. 启动实时增强版可视化界面")
    print("")
    print("  8. 退出")
    print("="*60)
    
    choice = input("\n请输入选项 (1-8): ").strip()
    
    if choice == '1':
        generate_data()
        run_analysis()
        demo_path_recommendation()
        launch_gui("standard")
    
    elif choice == '2':
        generate_data()
        print("\n数据生成完成！可以选择选项3进行分析或选项4/7启动界面。")
    
    elif choice == '3':
        if not os.path.exists("./data/stations.csv"):
            print("错误：数据文件不存在，请先运行选项2生成数据。")
            sys.exit(1)
        run_analysis()
    
    elif choice == '4':
        if not os.path.exists("./data/stations.csv"):
            print("错误：数据文件不存在，请先运行选项2生成数据。")
            sys.exit(1)
        launch_gui("standard")
    
    elif choice == '5':
        if not os.path.exists("./data/stations.csv"):
            print("错误：数据文件不存在，正在生成...")
            generate_data()
        demo_path_recommendation()
    
    elif choice == '6':
        if not os.path.exists("./data/stations.csv"):
            print("错误：数据文件不存在，正在生成...")
            generate_data()
        demo_realtime_system()
    
    elif choice == '7':
        if not os.path.exists("./data/stations.csv"):
            print("错误：数据文件不存在，请先运行选项2生成数据。")
            sys.exit(1)
        launch_gui("realtime")
    
    elif choice == '8':
        print("\n感谢使用城市脉搏平台！再见！")
        sys.exit(0)
    
    else:
        print("\n无效选项，请重新运行程序并选择有效的选项。")
        sys.exit(1)
    
    print("\n" + "="*60)
    print("程序执行完成！")
    print("="*60)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\n\n程序被用户中断。")
        sys.exit(0)
    except Exception as e:
        print(f"\n程序执行出错: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)
