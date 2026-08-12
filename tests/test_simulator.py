import pytest
from src.simulator import Train, CorridorConfig, simulate_corridor, compare_scenarios

@pytest.fixture
def basic_config():
    return CorridorConfig(
        block_names=["B1", "B2"],
        block_distances=[10.0, 10.0],
        block_speeds=[100.0, 100.0],
        loop_capacities={"S1": 2, "S2": 2, "S3": 2}
    )

def test_train_process_no_hold(basic_config):
    t1 = Train("T1", priority=1, speed_kmh=100.0)
    res = simulate_corridor([t1], {}, basic_config)
    assert len(res) == 1
    assert res[0].total_delay == 0.0

def test_hold_decision_adds_delay(basic_config):
    t1 = Train("T1", priority=1, speed_kmh=100.0)
    res = simulate_corridor([t1], {"T1": {"B1": 15.0}}, basic_config)
    assert len(res) == 1
    assert res[0].total_delay == 15.0

def test_priority_resource_ordering(basic_config):
    # Two trains entering at same time, T1 has higher priority (lower number)
    t1 = Train("T1", priority=1, speed_kmh=100.0)
    t2 = Train("T2", priority=5, speed_kmh=100.0)
    
    res = simulate_corridor([t1, t2], {}, basic_config)
    
    # T1 should have 0 delay, T2 should wait for T1
    res_t1 = next(r for r in res if r.train_id == "T1")
    res_t2 = next(r for r in res if r.train_id == "T2")
    
    assert res_t1.total_delay == 0.0
    assert res_t2.total_delay > 0.0
    assert res_t1.exit_time < res_t2.exit_time

def test_compare_scenarios_shows_improvement(basic_config):
    t1 = Train("T1", priority=1, speed_kmh=100.0)
    
    # Baseline holds T1, optimized does not
    base = {"T1": {"B1": 15.0}}
    opt = {"T1": {"B1": 0.0}}
    
    comp = compare_scenarios(base, opt, [t1], basic_config)
    assert comp["savings_minutes"] == 15.0
    assert comp["savings_percentage"] == 100.0
