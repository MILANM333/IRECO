from dataclasses import dataclass
from typing import List, Dict
from ortools.sat.python import cp_model

@dataclass
class TrainSlot:
    train_id: str
    priority_weight: int
    sched_entry: int
    traverse_time: int
    max_delay: int = 120

def solve_train_dispatch(trains: List[TrainSlot], headway: int = 3, time_limit_seconds: float = 30.0) -> dict:
    """Full CP-SAT formulation for train dispatching."""
    model = cp_model.CpModel()
    
    # Variables
    entry_vars = {}
    exit_vars = {}
    delay_vars = {}
    
    for t in trains:
        entry_vars[t.train_id] = model.NewIntVar(t.sched_entry, t.sched_entry + t.max_delay, f'entry_{t.train_id}')
        exit_vars[t.train_id] = model.NewIntVar(t.sched_entry + t.traverse_time, t.sched_entry + t.traverse_time + t.max_delay, f'exit_{t.train_id}')
        delay_vars[t.train_id] = model.NewIntVar(0, t.max_delay, f'delay_{t.train_id}')
        
        # Traversal constraint
        model.Add(exit_vars[t.train_id] == entry_vars[t.train_id] + t.traverse_time)
        # Delay constraint
        model.Add(delay_vars[t.train_id] == entry_vars[t.train_id] - t.sched_entry)
        
    # Pairwise sequencing with headway (safety: next entry >= previous EXIT + headway)
    for i, t1 in enumerate(trains):
        for j, t2 in enumerate(trains):
            if i >= j: continue

            b = model.NewBoolVar(f'seq_{t1.train_id}_{t2.train_id}')

            # if b == 1: t1 precedes t2  →  t2 entry >= t1 exit + headway
            model.Add(entry_vars[t2.train_id] >= exit_vars[t1.train_id] + headway).OnlyEnforceIf(b)
            # if b == 0: t2 precedes t1  →  t1 entry >= t2 exit + headway
            model.Add(entry_vars[t1.train_id] >= exit_vars[t2.train_id] + headway).OnlyEnforceIf(b.Not())

    # Objective: minimize weighted delay
    model.Minimize(sum(delay_vars[t.train_id] * t.priority_weight for t in trains))
    
    solver = cp_model.CpSolver()
    solver.parameters.max_time_in_seconds = time_limit_seconds
    status = solver.Solve(model)
    
    if status in (cp_model.OPTIMAL, cp_model.FEASIBLE):
        per_train = {}
        for t in trains:
            per_train[t.train_id] = {
                "entry": solver.Value(entry_vars[t.train_id]),
                "delay": solver.Value(delay_vars[t.train_id])
            }
        # Sort by entry time
        sequence = sorted(per_train.keys(), key=lambda k: per_train[k]["entry"])
        return {
            "status": solver.StatusName(status),
            "objective_value": solver.ObjectiveValue(),
            "per_train_results": per_train,
            "sequence": sequence
        }
    return {"status": solver.StatusName(status)}

def greedy_baseline(trains: List[TrainSlot], headway: int = 3) -> dict:
    """Simple FCFS greedy solution for benchmarking."""
    # Sort strictly by scheduled entry
    sorted_trains = sorted(trains, key=lambda t: t.sched_entry)
    
    per_train = {}
    current_time = 0
    objective = 0
    
    for t in sorted_trains:
        actual_entry = max(current_time, t.sched_entry)
        delay = actual_entry - t.sched_entry
        if delay > t.max_delay:
             delay = t.max_delay
             actual_entry = t.sched_entry + t.max_delay
             
        per_train[t.train_id] = {"entry": actual_entry, "delay": delay}
        objective += delay * t.priority_weight
        current_time = actual_entry + headway
        
    return {
        "status": "HEURISTIC",
        "objective_value": objective,
        "per_train_results": per_train,
        "sequence": [t.train_id for t in sorted_trains]
    }

def compute_delay_savings(optimal: dict, baseline: dict) -> dict:
    """Returns percentage improvement."""
    opt_obj = optimal.get("objective_value", 0)
    base_obj = baseline.get("objective_value", 0)
    
    savings = base_obj - opt_obj
    pct = (savings / base_obj * 100) if base_obj > 0 else 0.0
    return {"savings": savings, "percentage": pct}

if __name__ == '__main__':
    trains = [
        TrainSlot("T1", 5, 0, 10),
        TrainSlot("T2", 1, 1, 15),
        TrainSlot("T3", 3, 2, 12),
        TrainSlot("T4", 2, 4, 10),
        TrainSlot("T5", 4, 5, 11)
    ]
    
    print("Running greedy baseline...")
    base_res = greedy_baseline(trains)
    print(base_res)
    
    print("\nRunning CP-SAT optimizer...")
    opt_res = solve_train_dispatch(trains)
    print(opt_res)
    
    print("\nSavings:")
    print(compute_delay_savings(opt_res, base_res))
