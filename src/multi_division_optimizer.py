import math
import time
from dataclasses import dataclass, field
from typing import List, Dict, Tuple, Optional
from ortools.sat.python import cp_model
from rich.console import Console
from rich.table import Table

@dataclass
class BlockSection:
    from_station: str
    to_station: str
    distance_km: float
    track_type: str          # 'single' or 'double'
    min_headway_min: int     # 10 for single, 3 for double
    max_speed_kmh: float     # section MPS
    is_boundary_section: bool = False  # True for GZB crossing

@dataclass
class StationCapacity:
    station_code: str
    num_loop_lines: int
    max_loop_length_m: float
    is_boundary_node: bool = False

@dataclass  
class OptimizedTrain:
    train_id: str
    priority_weight: float
    is_hard_constraint: bool
    sched_entry_min: int     # scheduled entry at first corridor station (integer minutes)
    stops: List[Tuple[str, int, int]]  # (station, sched_arr_min, sched_dep_min)
    max_speed_kmh: float
    length_m: float
    train_type: str

@dataclass
class OptimizationResult:
    status: str              # 'OPTIMAL', 'FEASIBLE', 'INFEASIBLE'
    objective_value: float   # weighted delay score
    solve_time_sec: float
    per_train: Dict[str, dict]  # train_id -> {station -> {arr, dep, delay, action}}
    total_weighted_delay: float
    boundary_violations: List[str]  # trains that violated C6
    delay_audit_log: List[dict]    # PAM-compatible records
    baseline_comparison: Optional[dict] = None # vs. greedy FCFS


class MultiDivisionOptimizer:
    CORRIDOR_STATIONS = ["NDLS", "GZB", "ALJN", "TDL", "ETW", "CNB"]
    STATION_DISTANCES = {"NDLS": 0.0, "GZB": 25.6, "ALJN": 155.6, "TDL": 210.6, "ETW": 300.6, "CNB": 440.0}
    BLOCK_SECTIONS = [
        BlockSection("NDLS", "GZB", 25.6, "double", 3, 130.0, is_boundary_section=True),
        BlockSection("GZB", "ALJN", 130.0, "double", 3, 130.0),
        BlockSection("ALJN", "TDL", 55.0, "double", 3, 130.0),
        BlockSection("TDL", "ETW", 90.0, "single", 10, 110.0),
        BlockSection("ETW", "CNB", 139.4, "double", 3, 130.0)
    ]
    BOUNDARY_STATION = "GZB"
    BOUNDARY_TOLERANCE_MIN = 10  # C6: committed time ± 10 min
    HORIZON_MIN = 240            # 4-hour planning window
    BIG_M = 500                  # big-M constant

    def __init__(self, station_capacities: Dict[str, StationCapacity], time_limit_sec: float = 60.0):
        self.station_capacities = station_capacities
        self.time_limit_sec = time_limit_sec

    def solve(self, trains: List[OptimizedTrain], boundary_commitments: Optional[Dict[str, int]] = None, warm_start: Optional[Dict] = None) -> OptimizationResult:
        model = cp_model.CpModel()
        
        arr = {}
        dep = {}
        delay = {}
        in_loop = {}
        seq = {}
        
        max_time = 1440  # Safely above HORIZON_MIN to allow for delays
        
        # 1. Decision variables
        for t in trains:
            arr[t.train_id] = {}
            dep[t.train_id] = {}
            delay[t.train_id] = {}
            in_loop[t.train_id] = {}
            
            for s_code, sched_arr, sched_dep in t.stops:
                arr[t.train_id][s_code] = model.NewIntVar(0, max_time, f"arr_{t.train_id}_{s_code}")
                dep[t.train_id][s_code] = model.NewIntVar(0, max_time, f"dep_{t.train_id}_{s_code}")
                delay[t.train_id][s_code] = model.NewIntVar(0, max_time, f"delay_{t.train_id}_{s_code}")
                in_loop[t.train_id][s_code] = model.NewBoolVar(f"in_loop_{t.train_id}_{s_code}")
                
                # C9 - Delay non-negativity and definition
                model.Add(delay[t.train_id][s_code] >= arr[t.train_id][s_code] - sched_arr)
                model.Add(delay[t.train_id][s_code] >= 0)
                
                # Hard constraint trains (ART/VVIP)
                if t.is_hard_constraint:
                    model.Add(arr[t.train_id][s_code] == sched_arr)
                    model.Add(dep[t.train_id][s_code] == sched_dep)
                    model.Add(in_loop[t.train_id][s_code] == 0)
                
                # C5 - Train length vs loop length
                if s_code in self.station_capacities:
                    cap = self.station_capacities[s_code]
                    if t.length_m > cap.max_loop_length_m:
                        model.Add(in_loop[t.train_id][s_code] == 0)

            # C8 - Crew duty time
            if "NDLS" in arr[t.train_id] and "CNB" in dep[t.train_id]:
                model.Add(dep[t.train_id]["CNB"] - dep[t.train_id]["NDLS"] <= 600)
                
            # C6 - Boundary constraint (PROXY at GZB)
            if boundary_commitments and t.train_id in boundary_commitments:
                if self.BOUNDARY_STATION in arr[t.train_id]:
                    comm_time = boundary_commitments[t.train_id]
                    model.Add(arr[t.train_id][self.BOUNDARY_STATION] <= comm_time + self.BOUNDARY_TOLERANCE_MIN)

        # C1 - Running time constraint and minimum dwell
        for t in trains:
            for i in range(len(t.stops) - 1):
                s1_code, s1_arr, s1_dep = t.stops[i]
                s2_code, s2_arr, s2_dep = t.stops[i+1]
                
                block = next((b for b in self.BLOCK_SECTIONS if b.from_station == s1_code and b.to_station == s2_code), None)
                if not block: continue
                
                run_speed = min(t.max_speed_kmh, block.max_speed_kmh)
                running_time = math.ceil((block.distance_km / run_speed) * 60)
                
                model.Add(arr[t.train_id][s2_code] >= dep[t.train_id][s1_code] + running_time)
                
                min_dwell = 2 if i > 0 else 0
                model.Add(dep[t.train_id][s1_code] >= arr[t.train_id][s1_code] + min_dwell)
                
                recovery_slack = max(0, (s1_dep - s1_arr) - min_dwell) if i > 0 else 0
                model.Add(delay[t.train_id][s2_code] >= delay[t.train_id][s1_code] - recovery_slack)
                
            # Last station departure equals arrival
            last_s = t.stops[-1][0]
            model.Add(dep[t.train_id][last_s] == arr[t.train_id][last_s])
            
        # Capacity and Sequence Constraints
        for b_idx, block in enumerate(self.BLOCK_SECTIONS):
            u = block.from_station
            v = block.to_station
            
            # Find all trains that traverse this block
            trains_on_block = []
            for t in trains:
                stations = [s[0] for s in t.stops]
                if u in stations and v in stations:
                    if stations.index(u) < stations.index(v):
                        trains_on_block.append(t)
                        
            # C2/C3 - Headway constraint
            for i in range(len(trains_on_block)):
                for j in range(i + 1, len(trains_on_block)):
                    t1 = trains_on_block[i]
                    t2 = trains_on_block[j]
                    
                    seq_var = model.NewBoolVar(f"seq_{t1.train_id}_{t2.train_id}_{u}_{v}")
                    seq[f"{t1.train_id}_{t2.train_id}_{b_idx}"] = seq_var
                    
                    # t1 before t2
                    model.Add(arr[t2.train_id][v] >= dep[t1.train_id][u] + block.min_headway_min).OnlyEnforceIf(seq_var)
                    if block.track_type == 'single':
                        model.Add(arr[t2.train_id][u] >= dep[t1.train_id][v] + block.min_headway_min).OnlyEnforceIf(seq_var)
                        
                    # t2 before t1
                    model.Add(arr[t1.train_id][v] >= dep[t2.train_id][u] + block.min_headway_min).OnlyEnforceIf(seq_var.Not())
                    if block.track_type == 'single':
                        model.Add(arr[t1.train_id][u] >= dep[t2.train_id][v] + block.min_headway_min).OnlyEnforceIf(seq_var.Not())
                        
                    # C_overtake - Speed-differential overtake on same section
                    if t1.train_type == 'Freight' and t2.train_type != 'Freight' and t2.max_speed_kmh > t1.max_speed_kmh:
                        catchup_margin = (block.distance_km * 60) / (t2.max_speed_kmh - t1.max_speed_kmh) * (t1.max_speed_kmh / t2.max_speed_kmh)
                        # Soft enforcement using CP-SAT logic: if t1 departs before t2 and diff is small, t1 must be in loop at u
                        # If t1 departs before t2:
                        diff = model.NewIntVar(-max_time, max_time, f"diff_{t1.train_id}_{t2.train_id}_{u}")
                        model.Add(diff == dep[t2.train_id][u] - dep[t1.train_id][u])
                        
                        is_close = model.NewBoolVar(f"is_close_{t1.train_id}_{t2.train_id}_{u}")
                        model.Add(diff < int(catchup_margin)).OnlyEnforceIf(is_close)
                        model.Add(diff >= int(catchup_margin)).OnlyEnforceIf(is_close.Not())
                        
                        t1_first_and_close = model.NewBoolVar(f"t1_first_and_close_{t1.train_id}_{t2.train_id}_{u}")
                        model.AddBoolAnd([seq_var, is_close]).OnlyEnforceIf(t1_first_and_close)
                        model.Add(in_loop[t1.train_id][u] == 1).OnlyEnforceIf(t1_first_and_close)
                        
                    elif t2.train_type == 'Freight' and t1.train_type != 'Freight' and t1.max_speed_kmh > t2.max_speed_kmh:
                        catchup_margin = (block.distance_km * 60) / (t1.max_speed_kmh - t2.max_speed_kmh) * (t2.max_speed_kmh / t1.max_speed_kmh)
                        diff = model.NewIntVar(-max_time, max_time, f"diff_{t2.train_id}_{t1.train_id}_{u}")
                        model.Add(diff == dep[t1.train_id][u] - dep[t2.train_id][u])
                        
                        is_close = model.NewBoolVar(f"is_close_{t2.train_id}_{t1.train_id}_{u}")
                        model.Add(diff < int(catchup_margin)).OnlyEnforceIf(is_close)
                        model.Add(diff >= int(catchup_margin)).OnlyEnforceIf(is_close.Not())
                        
                        t2_first_and_close = model.NewBoolVar(f"t2_first_and_close_{t2.train_id}_{t1.train_id}_{u}")
                        model.AddBoolAnd([seq_var.Not(), is_close]).OnlyEnforceIf(t2_first_and_close)
                        model.Add(in_loop[t2.train_id][u] == 1).OnlyEnforceIf(t2_first_and_close)

        # C4 - Loop capacity
        for s_code, cap in self.station_capacities.items():
            if s_code == "NDLS" or s_code == "CNB":
                continue # Assume terminals have enough capacity
                
            trains_at_s = [t for t in trains if s_code in [s[0] for s in t.stops]]
            # A train is in a loop if in_loop = 1. We cannot exceed num_loop_lines concurrently.
            # To avoid creating full time-indexed variables, we just bound the total simultaneous overlaps.
            # Simplified for Phase 1: limit sum of in_loop over a specific time window, or just sum overall if simplistic.
            # Since exact overlap requires interval variables which CP-SAT supports via NoOverlap / Cumulative:
            intervals = []
            demands = []
            for t in trains_at_s:
                duration = model.NewIntVar(0, max_time, f"dur_{t.train_id}_{s_code}")
                model.Add(duration == dep[t.train_id][s_code] - arr[t.train_id][s_code])
                interval = model.NewIntervalVar(arr[t.train_id][s_code], duration, dep[t.train_id][s_code], f"interval_{t.train_id}_{s_code}")
                intervals.append(interval)
                demands.append(in_loop[t.train_id][s_code])
                
            model.AddCumulative(intervals, demands, cap.num_loop_lines)
            
        # C7 - No deadlock on single-track (TDL-ETW)
        # TODO: Extend for bidirectional traffic (currently all NDLS->CNB)
        
        # 12. Objective
        objective_terms = []
        for t in trains:
            if not t.is_hard_constraint:
                dest = t.stops[-1][0]
                objective_terms.append(t.priority_weight * delay[t.train_id][dest])
        
        model.Minimize(sum(objective_terms))
        
        # Solve
        solver = cp_model.CpSolver()
        solver.parameters.max_time_in_seconds = self.time_limit_sec
        start_time = time.time()
        status_code = solver.Solve(model)
        solve_time = time.time() - start_time
        
        status_str = {
            cp_model.OPTIMAL: 'OPTIMAL',
            cp_model.FEASIBLE: 'FEASIBLE',
            cp_model.INFEASIBLE: 'INFEASIBLE',
            cp_model.MODEL_INVALID: 'INVALID',
            cp_model.UNKNOWN: 'UNKNOWN'
        }.get(status_code, 'UNKNOWN')
        
        if status_code in (cp_model.OPTIMAL, cp_model.FEASIBLE):
            per_train = {}
            total_weighted_delay = 0
            boundary_violations = []
            
            for t in trains:
                per_train[t.train_id] = {}
                dest = t.stops[-1][0]
                if not t.is_hard_constraint:
                    total_weighted_delay += t.priority_weight * solver.Value(delay[t.train_id][dest])
                
                for s_code, sched_arr, sched_dep in t.stops:
                    a_val = solver.Value(arr[t.train_id][s_code])
                    d_val = solver.Value(dep[t.train_id][s_code])
                    del_val = solver.Value(delay[t.train_id][s_code])
                    il_val = solver.Value(in_loop[t.train_id][s_code])
                    
                    action = 'PASS'
                    if d_val > a_val + (2 if s_code != t.stops[0][0] else 0):
                        action = 'HOLD_LOOP' if il_val else 'RUNNING_LATE'
                        
                    per_train[t.train_id][s_code] = {
                        'arr': a_val,
                        'dep': d_val,
                        'delay': del_val,
                        'action': action,
                        'sched_arr': sched_arr,
                        'sched_dep': sched_dep
                    }
                    
                if boundary_commitments and t.train_id in boundary_commitments:
                    if self.BOUNDARY_STATION in per_train[t.train_id]:
                        actual_gzb = per_train[t.train_id][self.BOUNDARY_STATION]['arr']
                        if actual_gzb > boundary_commitments[t.train_id] + self.BOUNDARY_TOLERANCE_MIN:
                            boundary_violations.append(t.train_id)
            
            audit_log = self._generate_delay_audit(solver, trains, arr, dep, delay, in_loop)
            
            return OptimizationResult(
                status=status_str,
                objective_value=solver.ObjectiveValue(),
                solve_time_sec=solve_time,
                per_train=per_train,
                total_weighted_delay=total_weighted_delay,
                boundary_violations=boundary_violations,
                delay_audit_log=audit_log
            )
        
        return OptimizationResult(status=status_str, objective_value=-1, solve_time_sec=solve_time, per_train={}, total_weighted_delay=-1, boundary_violations=[], delay_audit_log=[])

    def greedy_fcfs_baseline(self, trains: List[OptimizedTrain]) -> OptimizationResult:
        sorted_trains = sorted(trains, key=lambda t: (-t.priority_weight, t.sched_entry_min))
        per_train = {}
        total_weighted_delay = 0
        
        # Keep track of block availability [from_station, to_station] -> next available free time
        block_free_time = {}
        for b in self.BLOCK_SECTIONS:
            block_free_time[(b.from_station, b.to_station)] = 0
            if b.track_type == 'single':
                block_free_time[(b.to_station, b.from_station)] = 0

        for t in sorted_trains:
            per_train[t.train_id] = {}
            current_time = t.sched_entry_min
            
            for i, (s_code, sched_arr, sched_dep) in enumerate(t.stops):
                if i > 0:
                    prev_s = t.stops[i-1][0]
                    block = next(b for b in self.BLOCK_SECTIONS if b.from_station == prev_s and b.to_station == s_code)
                    
                    # Wait for block headway
                    current_time = max(current_time, block_free_time[(prev_s, s_code)])
                    
                    run_speed = min(t.max_speed_kmh, block.max_speed_kmh)
                    running_time = math.ceil((block.distance_km / run_speed) * 60)
                    current_time += running_time
                    
                    # Update block free time
                    block_free_time[(prev_s, s_code)] = current_time - running_time + block.min_headway_min
                    if block.track_type == 'single':
                        block_free_time[(s_code, prev_s)] = current_time + block.min_headway_min

                arr_time = current_time
                current_time = max(current_time, sched_dep) # wait until scheduled dep
                if i > 0 and i < len(t.stops) - 1:
                    current_time = max(current_time, arr_time + 2) # min dwell
                    
                per_train[t.train_id][s_code] = {
                    'arr': arr_time,
                    'dep': current_time,
                    'delay': max(0, arr_time - sched_arr),
                    'action': 'PASS' if arr_time <= sched_arr else 'RUNNING_LATE',
                    'sched_arr': sched_arr,
                    'sched_dep': sched_dep
                }
            
            dest = t.stops[-1][0]
            if not t.is_hard_constraint:
                total_weighted_delay += t.priority_weight * per_train[t.train_id][dest]['delay']
                
        return OptimizationResult(
            status='HEURISTIC',
            objective_value=total_weighted_delay,
            solve_time_sec=0.0,
            per_train=per_train,
            total_weighted_delay=total_weighted_delay,
            boundary_violations=[],
            delay_audit_log=[]
        )

    def _generate_delay_audit(self, solver, trains, arr_vars, dep_vars, delay_vars, in_loop_vars) -> List[dict]:
        audit_log = []
        for t in trains:
            prev_delay = 0
            for s_code, _, _ in t.stops:
                del_val = solver.Value(delay_vars[t.train_id][s_code])
                if del_val > 0:
                    il_val = solver.Value(in_loop_vars[t.train_id][s_code])
                    reason = 'LOOP_ASSIGNED' if il_val else 'HEADWAY_CONFLICT'
                    # More specific reasons could be derived from constraint active statuses
                    
                    audit_log.append({
                        'train_id': t.train_id,
                        'station': s_code,
                        'action': 'HOLD_LOOP' if il_val else 'RUNNING_LATE',
                        'delay_min': del_val,
                        'reason': reason,
                        'responsibility': 'Traffic_Optimization',
                        'is_secondary': del_val > prev_delay
                    })
                prev_delay = del_val
        return audit_log

    def print_solution(self, result: OptimizationResult):
        console = Console()
        console.print(f"\n[bold green]Optimization Status:[/bold green] {result.status} (Time: {result.solve_time_sec:.2f}s)")
        console.print(f"[bold blue]Total Weighted Delay:[/bold blue] {result.total_weighted_delay:.1f}\n")
        
        for train_id, stops in result.per_train.items():
            table = Table(title=f"Train: {train_id}")
            table.add_column("Station", style="cyan")
            table.add_column("Sched Arr/Dep", style="magenta")
            table.add_column("Actual Arr/Dep", style="green")
            table.add_column("Delay", justify="right", style="red")
            table.add_column("Action", style="yellow")
            
            for s_code, data in stops.items():
                sched = f"{data['sched_arr']:03d}/{data['sched_dep']:03d}"
                actual = f"{data['arr']:03d}/{data['dep']:03d}"
                table.add_row(
                    s_code, 
                    sched, 
                    actual, 
                    str(data['delay']), 
                    data['action']
                )
            console.print(table)


if __name__ == '__main__':
    caps = {
        "GZB": StationCapacity("GZB", 4, 1500, True),
        "ALJN": StationCapacity("ALJN", 6, 1500),
        "TDL": StationCapacity("TDL", 4, 1500),
        "ETW": StationCapacity("ETW", 4, 1500)
    }
    
    stops_base = [("NDLS", 0, 0), ("GZB", 20, 20), ("ALJN", 90, 92), ("TDL", 120, 122), ("ETW", 180, 182), ("CNB", 250, 250)]
    
    def shift_stops(stops, shift):
        return [(s, a + shift, d + shift) for s, a, d in stops]
    
    test_trains = [
        OptimizedTrain("VB-2001", 12.0, False, 0, shift_stops(stops_base, 0), 130.0, 400.0, "VandeBharat"),
        OptimizedTrain("RAJ-12301", 10.0, False, 10, shift_stops(stops_base, 10), 130.0, 600.0, "Rajdhani"),
        OptimizedTrain("SH-12003", 8.0, False, 20, shift_stops(stops_base, 20), 130.0, 500.0, "Shatabdi"),
        OptimizedTrain("SF-12419", 5.0, False, 30, shift_stops(stops_base, 30), 110.0, 600.0, "Superfast"),
        OptimizedTrain("FR-9901", 1.0, False, 5, shift_stops(stops_base, 5), 75.0, 1200.0, "Freight"),
    ]
    
    opt = MultiDivisionOptimizer(station_capacities=caps, time_limit_sec=10.0)
    
    print("Running Baseline FCFS...")
    res_base = opt.greedy_fcfs_baseline(test_trains)
    opt.print_solution(res_base)
    
    print("\nRunning CP-SAT Optimizer...")
    res_opt = opt.solve(test_trains, boundary_commitments={"VB-2001": 25})
    opt.print_solution(res_opt)
    
    print(f"\nDelay Savings: {res_base.total_weighted_delay - res_opt.total_weighted_delay:.1f}")
