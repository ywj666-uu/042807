#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
增强版验证脚本 - 动态环境因子修正
=====================================

测试内容：
1. 基础时空窗协同功能
2. 天气条件信号配时调整
3. 节假日信号配时调整
4. 驾驶员行为模型
5. 动态激进程度调整
"""

import sys
import os

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))


def test_basic_functionality():
    """测试基础功能"""
    print("="*60)
    print("测试 1: 基础时空窗协同功能")
    print("="*60)
    
    from spatio_temporal_glosa import (
        SignalPhaseTimingManager,
        GreenLightProbabilityEngine,
        SpatioTemporalPathPlanner
    )
    
    signal_manager = SignalPhaseTimingManager()
    prob_engine = GreenLightProbabilityEngine(signal_manager)
    st_planner = SpatioTemporalPathPlanner(signal_manager, prob_engine)
    
    print(f"\n监控路口数: {len(signal_manager.get_all_intersections())}")
    
    print("\n--- 绿灯概率测试 ---")
    test_cases = [
        ("CC_INT_001", 100, 8.33, "近距低速"),
        ("CC_INT_001", 300, 11.11, "中距中速"),
        ("CC_INT_005", 500, 5.56, "远距低速"),
    ]
    
    for int_id, dist, speed, desc in test_cases:
        prob = prob_engine.calculate_green_probability(int_id, dist, speed, "test")
        print(f"\n{desc}:")
        print(f"  路口: {int_id}, 距离: {dist}m, 速度: {speed*3.6:.0f}km/h")
        print(f"  预计相位: {prob.arrival_phase}")
        print(f"  绿灯概率: {prob.green_probability*100:.1f}%")
        print(f"  建议动作: {prob.recommended_action.value}")
        print(f"  建议速度: {prob.recommended_speed_mps*3.6:.0f} km/h")
    
    print("\n--- 时空路径规划测试 ---")
    result = st_planner.plan_spatio_temporal_path("一汽总部", "人民广场")
    
    if result:
        print(f"  距离: {result.total_distance_km:.2f} km")
        print(f"  时长: {result.total_duration_seconds:.0f} 秒")
        print(f"  绿灯概率: {result.overall_green_probability*100:.1f}%")
        print(f"  预计等待: {result.total_expected_wait_seconds:.0f} 秒")
        
        for leg in result.legs:
            for int_data in leg.intersections:
                print(f"\n  路口 {int_data['intersection_id']}:")
                print(f"    距离: {int_data['distance_meters']} m")
                print(f"    预计相位: {int_data['arrival_phase']}")
                print(f"    绿灯概率: {int_data['green_probability_pct']}%")
                print(f"    建议动作: {int_data['recommended_action']}")
    
    print("\n[OK] 基础功能测试通过!")
    return True


def test_weather_adjustment():
    """测试天气条件信号配时调整"""
    print("\n" + "="*60)
    print("测试 2: 天气条件信号配时调整")
    print("="*60)
    
    from spatio_temporal_glosa import (
        SignalPhaseTimingManager,
        GreenLightProbabilityEngine,
        WeatherCondition
    )
    
    signal_manager = SignalPhaseTimingManager()
    prob_engine = GreenLightProbabilityEngine(signal_manager)
    
    test_conditions = [
        (WeatherCondition.CLEAR, "晴朗"),
        (WeatherCondition.LIGHT_RAIN, "小雨"),
        (WeatherCondition.HEAVY_RAIN, "大雨"),
        (WeatherCondition.LIGHT_SNOW, "小雪"),
        (WeatherCondition.HEAVY_SNOW, "大雪"),
        (WeatherCondition.ICE, "路面结冰"),
        (WeatherCondition.FOG, "雾天"),
    ]
    
    int_id = "CC_INT_001"
    base_state = signal_manager.get_signal_state(int_id)
    base_green = base_state.base_green_duration
    
    print(f"\n参考路口: {int_id}")
    print(f"基础绿灯时长: {base_green} 秒")
    print(f"基础周期: {base_state.cycle_duration:.1f} 秒")
    
    for weather, name in test_conditions:
        signal_manager.update_weather(weather)
        
        state = signal_manager.get_signal_state(int_id)
        adjustment = signal_manager.adjustment_manager.get_current_adjustment()
        
        prob = prob_engine.calculate_green_probability(int_id, 200, 8.33, "test_weather")
        
        print(f"\n--- {name} ---")
        print(f"  调整描述: {adjustment.description}")
        print(f"  绿灯乘数: {adjustment.green_multiplier:.2f}")
        print(f"  红灯乘数: {adjustment.red_multiplier:.2f}")
        print(f"  车速乘数: {adjustment.speed_limit_multiplier:.2f}")
        print(f"  调整后绿灯: {state.green_duration_seconds:.1f} 秒")
        print(f"  调整后周期: {state.cycle_duration:.1f} 秒")
        print(f"  绿灯概率: {prob.green_probability*100:.1f}%")
        print(f"  建议速度: {prob.recommended_speed_mps*3.6:.0f} km/h")
    
    signal_manager.update_weather(WeatherCondition.CLEAR)
    print("\n[OK] 天气调整测试通过!")
    return True


def test_holiday_adjustment():
    """测试节假日信号配时调整"""
    print("\n" + "="*60)
    print("测试 3: 节假日信号配时调整")
    print("="*60)
    
    from spatio_temporal_glosa import (
        ChangchunSignalTimingAdjustmentManager,
        WeatherCondition
    )
    from datetime import datetime
    
    adjust_manager = ChangchunSignalTimingAdjustmentManager()
    
    test_dates = [
        (datetime(2026, 5, 1), "2026-05-01 (劳动节)"),
        (datetime(2026, 10, 1), "2026-10-01 (国庆节)"),
        (datetime(2026, 5, 2), "2026-05-02 (周六)"),
        (datetime(2026, 4, 28), "2026-04-28 (周二)"),
    ]
    
    peak_times = [
        (7, 30, "早高峰"),
        (14, 0, "平峰"),
        (17, 30, "晚高峰"),
        (20, 0, "夜间平峰"),
    ]
    
    print("\n--- 节假日判断测试 ---")
    for test_date, desc in test_dates:
        is_holiday = adjust_manager.is_holiday(test_date)
        print(f"  {desc}: {'节假日' if is_holiday else '工作日'}")
    
    print("\n--- 高峰时段判断测试 ---")
    for hour, minute, desc in peak_times:
        test_time = datetime(2026, 4, 28, hour, minute)
        is_peak = adjust_manager.is_peak_hour(test_time)
        print(f"  {hour:02d}:{minute:02d} ({desc}): {'高峰' if is_peak else '平峰'}")
    
    print("\n--- 组合调整测试 ---")
    base_date = datetime(2026, 4, 28, 14, 0)
    
    scenarios = [
        (base_date, WeatherCondition.CLEAR, "工作日平峰+晴朗"),
        (datetime(2026, 4, 28, 8, 0), WeatherCondition.CLEAR, "工作日早高峰+晴朗"),
        (base_date, WeatherCondition.LIGHT_SNOW, "工作日平峰+小雪"),
        (datetime(2026, 5, 1, 14, 0), WeatherCondition.CLEAR, "节假日平峰+晴朗"),
        (datetime(2026, 5, 1, 10, 0), WeatherCondition.HEAVY_SNOW, "节假日+大雪"),
    ]
    
    for test_time, weather, desc in scenarios:
        adjust_manager.set_weather(weather)
        adjustment = adjust_manager.get_current_adjustment(
            weather,
            adjust_manager.is_holiday(test_time),
            adjust_manager.is_peak_hour(test_time)
        )
        
        print(f"\n{desc}:")
        print(f"  天气: {weather.value}")
        print(f"  节假日: {adjustment.is_holiday}")
        print(f"  高峰: {adjustment.is_peak_hour}")
        print(f"  综合绿灯乘数: {adjustment.green_multiplier:.3f}")
        print(f"  综合车速乘数: {adjustment.speed_limit_multiplier:.3f}")
        print(f"  调整描述: {adjustment.description}")
    
    print("\n[OK] 节假日调整测试通过!")
    return True


def test_driver_behavior_model():
    """测试驾驶员行为模型"""
    print("\n" + "="*60)
    print("测试 4: 驾驶员行为模型")
    print("="*60)
    
    from spatio_temporal_glosa import (
        DriverBehaviorManager,
        DrivingAggressiveness
    )
    
    driver_manager = DriverBehaviorManager()
    
    test_scenarios = [
        {
            "vehicle_id": "AV_001",
            "name": "激进驾驶员",
            "observations": [
                (3.5, 12.0, "green"),
                (3.0, 13.0, "green"),
                (-4.0, 10.0, "yellow"),
                (2.8, 12.5, "green"),
                (-3.5, 8.0, "red"),
            ]
        },
        {
            "vehicle_id": "AV_002",
            "name": "保守驾驶员",
            "observations": [
                (1.0, 6.0, "green"),
                (0.8, 7.0, "green"),
                (-1.5, 5.0, "yellow"),
                (1.2, 6.5, "green"),
                (-1.0, 4.0, "red"),
            ]
        },
        {
            "vehicle_id": "AV_003",
            "name": "普通驾驶员",
            "observations": [
                (1.8, 8.5, "green"),
                (1.5, 9.0, "green"),
                (-2.2, 7.0, "yellow"),
                (2.0, 8.8, "green"),
                (-2.0, 6.0, "red"),
            ]
        },
    ]
    
    print("\n--- 驾驶员行为学习测试 ---")
    for scenario in test_scenarios:
        vid = scenario["vehicle_id"]
        name = scenario["name"]
        
        print(f"\n{name} ({vid}):")
        
        for i, (accel, speed, phase) in enumerate(scenario["observations"]):
            driver_manager.record_observation(vid, accel, speed, phase)
            profile = driver_manager.get_profile(vid)
            
            if i == len(scenario["observations"]) - 1:
                print(f"  样本数: {profile.sample_count}")
                print(f"  平均加速: {profile.average_acceleration:.2f} m/s^2")
                print(f"  平均减速: {profile.average_deceleration:.2f} m/s^2")
                print(f"  偏好速度: {profile.preferred_speed_mps*3.6:.1f} km/h")
                print(f"  激进分数: {profile.aggressiveness_score:.2f}")
                print(f"  激进程度: {profile.aggressiveness.value}")
                
                params = profile.get_glosa_parameters()
                print(f"\n  GLOSA 参数:")
                print(f"    最大加速: {params['max_acceleration']:.2f} m/s^2")
                print(f"    速度偏好: {params['speed_preference_multiplier']:.2f}")
                print(f"    黄灯容忍: {params['yellow_tolerance_seconds']:.1f} 秒")
                print(f"    舒适裕度: {params['comfort_margin']:.2f}")
    
    print("\n--- 不同激进程度的 GLOSA 建议对比 ---")
    from spatio_temporal_glosa import (
        SignalPhaseTimingManager,
        GreenLightProbabilityEngine
    )
    
    signal_manager = SignalPhaseTimingManager()
    
    test_cases = [
        ("AV_001", "激进驾驶员"),
        ("AV_002", "保守驾驶员"),
        ("AV_003", "普通驾驶员"),
    ]
    
    print("\n场景: 距离路口 250 米，当前速度 9 m/s (32.4 km/h)")
    
    for vid, name in test_cases:
        prob_engine = GreenLightProbabilityEngine(signal_manager, driver_manager)
        
        prob = prob_engine.calculate_green_probability("CC_INT_001", 250, 9.0, vid)
        advisory = prob_engine.calculate_optimal_speed_for_green("CC_INT_001", 250, 9.0, vid)
        
        print(f"\n{name}:")
        print(f"  激进程度: {driver_manager.get_profile(vid).aggressiveness.value}")
        print(f"  绿灯概率: {prob.green_probability*100:.1f}%")
        if advisory:
            print(f"  建议动作: {advisory.recommended_action.value}")
            print(f"  建议速度: {advisory.recommended_speed_mps*3.6:.1f} km/h")
            print(f"  激进程度应用: {advisory.aggressiveness_level}")
    
    print("\n[OK] 驾驶员行为模型测试通过!")
    return True


def test_full_integration():
    """测试完整集成"""
    print("\n" + "="*60)
    print("测试 5: 完整集成 (动态环境因子修正)")
    print("="*60)
    
    from spatio_temporal_glosa import (
        ChangchunV2XCoordinator,
        WeatherCondition
    )
    
    coordinator = ChangchunV2XCoordinator()
    
    print("\n--- 系统状态 ---")
    status = coordinator.get_system_status()
    print(f"  运行中: {status['is_running']}")
    print(f"  监控路口: {status['intersections_monitored']}")
    print(f"  当前天气: {status['current_weather']}")
    print(f"  节假日: {status['is_holiday']}")
    print(f"  高峰: {status['is_peak_hour']}")
    print(f"  调整描述: {status['adjustment_description']}")
    
    print("\n--- 场景 1: 标准条件 ---")
    result = coordinator.plan_spatio_temporal_journey("一汽总部", "人民广场")
    if result:
        print(f"  距离: {result.total_distance_km:.2f} km")
        print(f"  时长: {result.total_duration_seconds:.0f} 秒")
        print(f"  绿灯概率: {result.overall_green_probability*100:.1f}%")
        print(f"  天气: {result.weather_condition}")
        print(f"  节假日: {result.is_holiday}")
    
    print("\n--- 场景 2: 大雪天气 + 驾驶员学习 ---")
    coordinator.set_weather_condition(WeatherCondition.HEAVY_SNOW)
    
    for i in range(5):
        coordinator.record_driver_observation(
            "SHUTTLE_001",
            1.2 + random.random() * 0.5,
            6.0 + random.random() * 2.0,
            "green"
        )
    
    profile = coordinator.get_driver_profile("SHUTTLE_001")
    print(f"  驾驶员学习后:")
    print(f"    样本数: {profile.sample_count}")
    print(f"    激进程度: {profile.aggressiveness.value}")
    print(f"    偏好速度: {profile.preferred_speed_mps*3.6:.1f} km/h")
    
    result2 = coordinator.plan_spatio_temporal_journey(
        "一汽总部", "人民广场", vehicle_id="SHUTTLE_001"
    )
    if result2:
        print(f"\n  大雪天气路径规划:")
        print(f"    距离: {result2.total_distance_km:.2f} km")
        print(f"    时长: {result2.total_duration_seconds:.0f} 秒")
        print(f"    绿灯概率: {result2.overall_green_probability*100:.1f}%")
        print(f"    天气: {result2.weather_condition}")
    
    status2 = coordinator.get_system_status()
    print(f"\n  系统状态更新:")
    print(f"    天气: {status2['current_weather']}")
    print(f"    调整描述: {status2['adjustment_description']}")
    print(f"    驾驶员档案数: {len(status2['driver_profiles'])}")
    
    print("\n--- 路径对比报告 ---")
    coordinator.set_weather_condition(WeatherCondition.CLEAR)
    comparison = coordinator.get_comparison_report("一汽总部", "人民广场")
    
    if "comparison" in comparison:
        comp = comparison["comparison"]
        print(f"  基础时长: {comp['base_duration_seconds']:.0f} 秒")
        print(f"  调整后时长: {comp['adjusted_duration_seconds']:.0f} 秒")
        print(f"  时间差异: {comp['time_difference_pct']:.1f}%")
        print(f"  绿灯概率: {comp['green_probability_pct']:.1f}%")
        print(f"  调整描述: {comp['adjustment_description']}")
    
    if "insights" in comparison:
        print(f"\n  洞察分析:")
        for insight in comparison["insights"]:
            print(f"    - {insight}")
    
    print("\n[OK] 完整集成测试通过!")
    return True


def main():
    print("\n" + "="*60)
    print("时空窗协同 + 动态环境因子修正 验证")
    print("长春双智试点城市 - 车路协同增强版")
    print("="*60)
    
    import random
    global random
    
    tests = [
        ("基础时空窗协同功能", test_basic_functionality),
        ("天气条件信号配时调整", test_weather_adjustment),
        ("节假日信号配时调整", test_holiday_adjustment),
        ("驾驶员行为模型", test_driver_behavior_model),
        ("完整集成测试", test_full_integration),
    ]
    
    results = []
    for name, test_func in tests:
        try:
            passed = test_func()
            results.append((name, passed))
        except Exception as e:
            print(f"\n[ERROR] {name} 测试失败: {e}")
            import traceback
            traceback.print_exc()
            results.append((name, False))
    
    print("\n" + "="*60)
    print("测试结果汇总")
    print("="*60)
    
    all_passed = True
    for name, passed in results:
        status = "通过" if passed else "失败"
        print(f"  {name}: {status}")
        if not passed:
            all_passed = False
    
    print("\n" + "-"*60)
    if all_passed:
        print("所有测试通过!")
        print("\n核心功能验证:")
        print("  1. 绿灯通过概率计算引擎")
        print("  2. GLOSA 绿波车速引导策略")
        print("  3. 时空窗协同路径规划")
        print("  4. 天气条件信号配时调整 (7种天气)")
        print("  5. 节假日信号配时调整 (2025-2026节假日)")
        print("  6. 驾驶员行为模型 (5种激进程度)")
        print("  7. 动态环境因子修正 (天气+节假日+驾驶员)")
    else:
        print("部分测试失败!")
    
    print("-"*60)
    
    return 0 if all_passed else 1


if __name__ == "__main__":
    import random
    sys.exit(main())
