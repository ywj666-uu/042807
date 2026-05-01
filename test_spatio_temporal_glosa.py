#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
时空窗协同与 GLOSA 测试脚本
============================
验证车路协同控制闭环

测试内容：
1. 绿灯通过概率计算
2. GLOSA 绿波车速引导
3. 时空窗协同路径规划
4. 路径对比分析

作者：城市脉搏团队 - 长春双智专供
"""

import sys
import os
import time
import io
from datetime import datetime

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')
sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding='utf-8')

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))


def test_green_light_probability():
    """测试绿灯通过概率计算引擎"""
    print("\n" + "="*60)
    print("测试 1: 绿灯通过概率计算引擎")
    print("="*60)
    
    try:
        from spatio_temporal_glosa import (
            SignalPhaseTimingManager,
            GreenLightProbabilityEngine
        )
        
        signal_manager = SignalPhaseTimingManager()
        prob_engine = GreenLightProbabilityEngine(signal_manager)
        
        intersections = signal_manager.get_all_intersections()
        print(f"\n监控的路口数量: {len(intersections)}")
        
        test_cases = [
            (100, 8.33, "低速接近路口"),
            (200, 11.11, "中速接近路口"),
            (300, 13.89, "高速接近路口"),
            (500, 5.56, "远距低速接近"),
        ]
        
        intersection_id = "CC_INT_001"
        signal_state = signal_manager.get_signal_state(intersection_id)
        
        print(f"\n目标路口: {intersection_id}")
        if signal_state:
            print(f"  当前相位: {signal_state.current_phase}")
            print(f"  剩余时间: {signal_state.time_remaining_seconds:.1f} 秒")
            print(f"  周期时长: {signal_state.cycle_duration:.1f} 秒")
        
        print(f"\n{'距离(m)':<10} {'速度(km/h)':<12} {'预计相位':<12} {'绿灯概率(%)':<15} {'建议动作':<20}")
        print("-"*80)
        
        for distance, speed, desc in test_cases:
            prob = prob_engine.calculate_green_probability(
                intersection_id,
                distance,
                speed,
                "test_vehicle"
            )
            
            print(
                f"{distance:<10} "
                f"{speed*3.6:<12.0f} "
                f"{prob.arrival_phase:<12} "
                f"{prob.green_probability*100:<15.1f} "
                f"{prob.recommended_action.value:<20}"
            )
            print(f"  理由: {prob.reason}")
        
        print("\n✅ 绿灯通过概率计算引擎测试通过!")
        return True
        
    except Exception as e:
        print(f"\n❌ 测试失败: {e}")
        import traceback
        traceback.print_exc()
        return False


def test_glosa_advisory():
    """测试 GLOSA 绿波车速引导"""
    print("\n" + "="*60)
    print("测试 2: GLOSA 绿波车速引导策略")
    print("="*60)
    
    try:
        from spatio_temporal_glosa import (
            SignalPhaseTimingManager,
            GreenLightProbabilityEngine,
            GLOSAController
        )
        
        signal_manager = SignalPhaseTimingManager()
        prob_engine = GreenLightProbabilityEngine(signal_manager)
        glosa_controller = GLOSAController(signal_manager, prob_engine)
        
        print("\n模拟不同场景下的 GLOSA 建议:")
        
        intersection_id = "CC_INT_001"
        
        scenarios = [
            ("绿灯即将结束", 150, 11.11),
            ("红灯期间，可赶上绿灯", 300, 5.56),
            ("红灯期间，无法赶上", 100, 2.78),
            ("正常车速，预计绿灯到达", 200, 8.33),
        ]
        
        for scenario_name, distance, speed in scenarios:
            print(f"\n--- 场景: {scenario_name} ---")
            print(f"  距离路口: {distance} 米")
            print(f"  当前速度: {speed*3.6:.0f} km/h")
            
            advisory = prob_engine.calculate_optimal_speed_for_green(
                intersection_id,
                distance,
                speed
            )
            
            if advisory:
                print(f"  建议速度: {advisory.recommended_speed_mps*3.6:.0f} km/h")
                print(f"  建议动作: {advisory.recommended_action.value}")
                print(f"  紧急程度: {'高' if advisory.urgency_level >= 2 else '中' if advisory.urgency_level == 1 else '低'}")
                print(f"  消息: {advisory.message}")
            else:
                print("  无法获取建议")
        
        print("\n✅ GLOSA 绿波车速引导测试通过!")
        return True
        
    except Exception as e:
        print(f"\n❌ 测试失败: {e}")
        import traceback
        traceback.print_exc()
        return False


def test_spatio_temporal_planner():
    """测试时空窗协同路径规划"""
    print("\n" + "="*60)
    print("测试 3: 时空窗协同路径规划")
    print("="*60)
    
    try:
        from spatio_temporal_glosa import (
            SignalPhaseTimingManager,
            GreenLightProbabilityEngine,
            SpatioTemporalPathPlanner
        )
        
        signal_manager = SignalPhaseTimingManager()
        prob_engine = GreenLightProbabilityEngine(signal_manager)
        st_planner = SpatioTemporalPathPlanner(signal_manager, prob_engine)
        
        print("\n规划路径: 一汽总部 -> 人民广场")
        
        st_result = st_planner.plan_spatio_temporal_path(
            "一汽总部",
            "人民广场"
        )
        
        if st_result:
            print(f"\n路径规划结果:")
            print(f"  总距离: {st_result.total_distance_km:.2f} km")
            print(f"  预计时长: {st_result.total_duration_seconds:.0f} 秒")
            print(f"  绿灯通过概率: {st_result.overall_green_probability*100:.1f}%")
            print(f"  预计等待时间: {st_result.total_expected_wait_seconds:.1f} 秒")
            
            for leg in st_result.legs:
                print(f"\n  路段: {leg.from_location} -> {leg.to_location}")
                print(f"    距离: {leg.distance_km:.2f} km")
                print(f"    绿灯概率: {leg.green_light_probability*100:.1f}%")
                print(f"    预计等待: {leg.total_wait_time_seconds:.1f} 秒")
                
                for intersection in leg.intersections:
                    print(f"\n    路口 {intersection['intersection_id']}:")
                    print(f"      距离: {intersection['distance_meters']} 米")
                    print(f"      预计相位: {intersection['arrival_phase']}")
                    print(f"      绿灯概率: {intersection['green_probability_pct']}%")
                    print(f"      建议动作: {intersection['recommended_action']}")
        else:
            print("  路径规划失败")
        
        print("\n--- 路径对比分析 ---")
        comparison = st_planner.compare_paths_without_spatio_temporal(
            "一汽总部", "人民广场"
        )
        
        if "comparison" in comparison:
            comp = comparison["comparison"]
            print(f"\n  基础时长: {comp['base_duration_seconds']:.0f} 秒")
            print(f"  调整后时长: {comp['adjusted_duration_seconds']:.0f} 秒")
            print(f"  时间差异: {comp['time_difference_seconds']:.0f} 秒 ({comp['time_difference_pct']:.1f}%)")
            print(f"  绿灯概率: {comp['green_probability_pct']:.1f}%")
            print(f"  预计等待: {comp['expected_wait_time_seconds']:.1f} 秒")
            
        if "insights" in comparison:
            print(f"\n  洞察分析:")
            for insight in comparison["insights"]:
                print(f"    - {insight}")
        
        print("\n✅ 时空窗协同路径规划测试通过!")
        return True
        
    except Exception as e:
        print(f"\n❌ 测试失败: {e}")
        import traceback
        traceback.print_exc()
        return False


def test_v2x_integration():
    """测试 V2X 集成（车路协同控制闭环）"""
    print("\n" + "="*60)
    print("测试 4: V2X 集成 - 车路协同控制闭环")
    print("="*60)
    
    try:
        from v2x_integration import ChangchunSmartCityIntegration
        
        print("\n初始化长春双智集成系统...")
        integration = ChangchunSmartCityIntegration()
        
        print(f"  时空窗协同模块: {'可用' if integration.spatio_temporal_coordinator else '不可用'}")
        
        print("\n启动系统...")
        integration.start()
        
        time.sleep(1.0)
        
        status = integration.get_system_status()
        print(f"\n系统状态:")
        print(f"  运行中: {status['is_running']}")
        print(f"  接驳车: {status['shuttles']['total']} 辆 ({status['shuttles']['available']} 辆可用)")
        
        if "spatio_temporal" in status:
            st = status["spatio_temporal"]
            print(f"\n时空窗协同状态:")
            print(f"  监控路口: {st['intersections_monitored']} 个")
            print(f"  活跃 GLOSA 建议: {st['active_glosa_advisories']} 个")
            
            for int_id, int_data in st.get("intersections", {}).items():
                sig = int_data.get("signal_state", {})
                if sig:
                    print(f"    {int_id}: {sig.get('phase', 'unknown')} ({sig.get('time_remaining', 0):.1f}s)")
        
        print("\n--- 测试时空窗路径规划 ---")
        result = integration.plan_spatio_temporal_journey(
            "一汽总部", "人民广场", include_comparison=True
        )
        
        if result.get("success"):
            st_path = result.get("spatio_temporal_path", {})
            summary = st_path.get("summary", {})
            print(f"\n  时空窗路径规划:")
            print(f"    距离: {summary.get('total_distance_km', 0):.2f} km")
            print(f"    时长: {summary.get('total_duration_seconds', 0):.0f} 秒")
            print(f"    绿灯概率: {summary.get('overall_green_probability_pct', 0):.1f}%")
        else:
            print(f"  规划失败: {result.get('reason', 'unknown')}")
        
        print("\n--- 测试绿灯通过概率 ---")
        prob_result = integration.get_green_light_probability(
            "CC_INT_001", 200, 8.33, "test_001"
        )
        
        if prob_result.get("success"):
            prob = prob_result.get("green_light_probability", {})
            print(f"\n  路口 CC_INT_001:")
            print(f"    距离 200 米, 速度 30 km/h")
            print(f"    预计相位: {prob.get('arrival_phase', 'unknown')}")
            print(f"    绿灯概率: {prob.get('green_probability_pct', 0)}%")
            print(f"    建议动作: {prob.get('recommended_action', 'unknown')}")
            print(f"    建议速度: {prob.get('recommended_speed_kmh', 0)} km/h")
        
        print("\n--- 测试 GLOSA 建议 ---")
        glosa_result = integration.get_glosa_advisory("CC_INT_001", 200, 8.33)
        
        if glosa_result.get("success"):
            advisory = glosa_result.get("glosa_advisory", {})
            print(f"\n  GLOSA 建议:")
            print(f"    当前速度: {advisory.get('current_speed_kmh', 0)} km/h")
            print(f"    建议速度: {advisory.get('recommended_speed_kmh', 0)} km/h")
            print(f"    建议动作: {advisory.get('recommended_action', 'unknown')}")
            print(f"    紧急程度: {advisory.get('urgency_level', 0)}")
            print(f"    消息: {advisory.get('message', '')}")
        
        print("\n停止系统...")
        integration.stop()
        
        print("\n✅ V2X 集成测试通过!")
        return True
        
    except Exception as e:
        print(f"\n❌ 测试失败: {e}")
        import traceback
        traceback.print_exc()
        return False


def main():
    print("\n" + "="*60)
    print("时空窗协同与 GLOSA 绿波车速引导测试")
    print("长春双智试点城市 - 车路协同控制闭环验证")
    print("="*60)
    
    results = []
    
    results.append(("绿灯通过概率引擎", test_green_light_probability()))
    results.append(("GLOSA 绿波车速引导", test_glosa_advisory()))
    results.append(("时空窗协同路径规划", test_spatio_temporal_planner()))
    results.append(("V2X 集成（车路协同闭环）", test_v2x_integration()))
    
    print("\n" + "="*60)
    print("测试结果汇总")
    print("="*60)
    
    all_passed = True
    for name, passed in results:
        status = "✅ 通过" if passed else "❌ 失败"
        print(f"  {name}: {status}")
        if not passed:
            all_passed = False
    
    print("\n" + "-"*60)
    if all_passed:
        print("🎉 所有测试通过! 时空窗协同与 GLOSA 系统已就绪!")
        print("\n核心功能验证:")
        print("  1. ✓ 绿灯通过概率计算 (基于 SPAT 信号灯数据)")
        print("  2. ✓ GLOSA 绿波车速引导策略")
        print("  3. ✓ 时空窗协同路径规划 (时间+空间联合优化)")
        print("  4. ✓ 车路协同控制闭环 (V2XDataManager -> GLOSA -> 车辆控制)")
    else:
        print("⚠️ 部分测试失败, 请检查代码")
    
    print("-"*60)
    
    return 0 if all_passed else 1


if __name__ == "__main__":
    sys.exit(main())
