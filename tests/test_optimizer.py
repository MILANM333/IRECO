import pytest
from src.optimizer import TrainSlot, solve_train_dispatch, greedy_baseline

@pytest.fixture
def two_trains():
    return [
        TrainSlot("T1", priority_weight=1, sched_entry=0, traverse_time=10),
        TrainSlot("T2", priority_weight=5, sched_entry=0, traverse_time=10) # T2 has higher priority weight (cost of delay)
    ]

def test_solve_basic_two_trains(two_trains):
    res = solve_train_dispatch(two_trains, headway=3)
    assert res["status"] in ["OPTIMAL", "FEASIBLE"]

    # T2 has higher penalty weight so should enter first (delay=0)
    t1 = res["per_train_results"]["T1"]
    t2 = res["per_train_results"]["T2"]
    assert t2["delay"] <= t1["delay"], "Higher-weight train should have less or equal delay"

def test_headway_constraint_satisfied(two_trains):
    headway = 5
    traverse_time = 10  # from fixture
    res = solve_train_dispatch(two_trains, headway=headway)

    e1 = res["per_train_results"]["T1"]["entry"]
    e2 = res["per_train_results"]["T2"]["entry"]
    min_gap = traverse_time + headway  # next entry >= previous exit + headway

    assert abs(e1 - e2) >= min_gap, (
        f"Headway violated: entry gap {abs(e1-e2)} < traverse_time+headway={min_gap}"
    )

def test_weighted_delay_minimized(two_trains):
    res = solve_train_dispatch(two_trains, headway=3)
    
    d1 = res["per_train_results"]["T1"]["delay"]
    d2 = res["per_train_results"]["T2"]["delay"]
    
    # Since T2 has weight 5, it should have less or equal delay to T1
    assert d2 <= d1

def test_greedy_vs_optimal(two_trains):
    opt = solve_train_dispatch(two_trains, headway=3)
    greedy = greedy_baseline(two_trains, headway=3)
    
    assert opt["objective_value"] <= greedy["objective_value"]
