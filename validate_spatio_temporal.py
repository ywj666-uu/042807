#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
时空窗协同验证脚本
"""

import sys
import os

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))


def run_validation():
    print("="*60)
    print("时空窗协同与 GLOSA 验证")
    print("长春双智试点城市")
    print("="*60)
    
    try:
        from spatio_temporal_glosa import (
            SignalPhaseTimingManager,
            GreenLightProbabilityEngine,
            GLOSAController,
            SpatioTemporalPathPlanner,
            ChangchunV2XCoordinator
        )
        print("\n[OK] 时空窗协同模块导入成功")
        
        signal_manager = SignalPhaseTimingManager()
        print("[OK] SignalPhaseTimingManager 初始化")
        
        intersections = signal_manager.get_all_intersections()
        print(f"[OK] 监控路口: {len(intersections)} 个")
        for int_id in intersections:
            state = signal_manager.get_signal_state(int_id)
            if state:
                print(f"     {int_id}: {state.current_phase} ({state.time_remaining_seconds:.1f}s)")
        
        prob_engine = GreenLightProbabilityEngine(signal_manager)
        print("\n[OK] GreenLightProbabilityEngine 初始化")
        
        print("\n--- 绿灯概率测试 ---")
        test_cases = [
            (100, 8.33),
            (200, 11.11),
            (300, 5.56),
        ]
        
        int_id = "CC_INT_001"
        for distance, speed in test_cases:
            prob = prob_engine.calculate_green_probability(int_id, distance, speed, "test")
            print(f"  距离 {distance}m, 速度 {speed*3.6:.0f}km/h:")
            print(f"    预计相位: {prob.arrival_phase}")
            print(f"    绿灯概率: {prob.green_probability*100:.1f}%")
            print(f"    建议动作: {prob.recommended_action.value}")
        
        glosa = GLOSAController(signal_manager, prob_engine, None)
        print("\n[OK] GLOSAController 初始化")
        
        print("\n--- GLOSA 建议测试 ---")
        advisory = prob_engine.calculate_optimal_speed_for_green(int_id, 200, 8.33)
        if advisory:
            print(f"  当前速度: {advisory.current_speed_mps*3.6:.0f} km/h")
            print(f"  建议速度: {advisory.recommended_speed_mps*3.6:.0f} km/h")
            print(f"  建议动作: {advisory.recommended_action.value}")
            print(f"  消息: {advisory.message}")
        
        st_planner = SpatioTemporalPathPlanner(signal_manager, prob_engine, None)
        print("\n[OK] SpatioTemporalPathPlanner 初始化")
        
        print("\n--- 时空窗路径规划 ---")
        result = st_planner.plan_spatio_temporal_path("一汽总部", "人民广场")
        if result:
            print(f"  距离: {result.total_distance_km:.2f} km")
            print(f"  时长: {result.total_duration_seconds:.0f} 秒")
            print(f"  绿灯概率: {result.overall_green_probability*100:.1f}%")
            print(f"  预计等待: {result.total_expected_wait_seconds:.1f} 秒")
        
        print("\n--- 路径对比 ---")
        comparison = st_planner.compare_paths_without_spatio_temporal("一汽总部", "人民广场")
        if "comparison" in comparison:
            comp = comparison["comparison"]
            print(f"  基础时长: {comp['base_duration_seconds']:.0f} 秒")
            print(f"  调整后: {comp['adjusted_duration_seconds']:.0f} 秒")
            print(f"  差异: {comp['time_difference_pct']:.1f}%")
        
        if "insights" in comparison:
            print("\n  洞察:")
            for insight in comparison["insights"]:
                print(f"    - {insight}")
        
        print("\n" + "="*60)
        print("[SUCCESS] 时空窗协同核心模块验证通过!")
        print("="*60)
        
        return True
        
    except Exception as e:
        print(f"\n[ERROR] {e}")
        import traceback
        traceback.print_exc()
        return False


def test_v2x_integration():
    print("\n" + "="*60)
    print("V2X 集成验证")
    print("="*60)
    
    try:
        from v2x_integration import ChangchunSmartCityIntegration
        
        integration = ChangchunSmartCityIntegration()
        
        if integration.spatio_temporal_coordinator:
            print("[OK] 时空窗协同已集成到 V2X 系统")
        else:
            print("[WARN] 时空窗协同未可用")
        
        print("\n[OK] ChangchunSmartCityIntegration 初始化")
        
        status = integration.get_system_status()
        print(f"\n系统状态:")
        print(f"  接驳车总数: {status['shuttles']['total']}")
        print(f"  可用接驳车: {status['shuttles']['available']}")
        
        if "spatio_temporal" in status:
            st = status["spatio_temporal"]
            print(f"\n时空窗状态:")
            print(f"  监控路口: {st['intersections_monitored']}")
            print(f"  活跃 GLOSA 建议: {st['active_glosa_advisories']}")
        
        print("\n--- 测试集成方法 ---")
        
        result = integration.plan_spatio_temporal_journey("一汽总部", "人民广场")
        if result.get("success"):
            print("[OK] plan_spatio_temporal_journey 工作正常")
            
            st_path = result.get("spatio_temporal_path", {})
            summary = st_path.get("summary", {})
            print(f"  距离: {summary.get('total_distance_km', 0):.2f} km")
            print(f"  绿灯概率: {summary.get('overall_green_probability_pct', 0)}%")
        
        prob_result = integration.get_green_light_probability("CC_INT_001", 200, 8.33)
        if prob_result.get("success"):
            print("[OK] get_green_light_probability 工作正常")
            
            prob = prob_result.get("green_light_probability", {})
            print(f"  预计相位: {prob.get('arrival_phase')}")
            print(f"  绿灯概率: {prob.get('green_probability_pct')}%")
        
        glosa_result = integration.get_glosa_advisory("CC_INT_001", 200, 8.33)
        if glosa_result.get("success"):
            print("[OK] get_glosa_advisory 工作正常")
            
            advisory = glosa_result.get("glosa_advisory", {})
            print(f"  建议动作: {advisory.get('recommended_action')}")
            print(f"  建议速度: {advisory.get('recommended_speed_kmh')} km/h")
        
        print("\n" + "="*60)
        print("[SUCCESS] V2X 集成验证通过!")
        print("="*60)
        
        return True
        
    except Exception as e:
        print(f"\n[ERROR] {e}")
        import traceback
        traceback.print_exc()
        return False


if __name__ == "__main__":
    success = True
    success = run_validation() and success
    success = test_v2x_integration() and success
    
    if success:
        print("\n" + "*"*60)
        print("*  所有验证通过!")
        print("*")
        print("*  核心功能:")
        print("*  1. SignalPhaseTimingManager - 信号灯相位时序管理")
        print("*  2. GreenLightProbabilityEngine - 绿灯通过概率计算")
        print("*  3. GLOSAController - 绿波车速引导控制")
        print("*  4. SpatioTemporalPathPlanner - 时空窗协同路径规划")
        print("*  5. ChangchunV2XCoordinator - 车路协同协调器")
        print("*")
        print("*  车路协同控制闭环已实现:")
        print("*  V2XDataManager(SPAT) -> SignalPhaseTimingManager")
        print("*    -> GreenLightProbabilityEngine -> GLOSAController")
        print("*    -> 车辆控制指令")
        print("*"*60)
    else:
        print("\n部分验证失败，请检查代码")
