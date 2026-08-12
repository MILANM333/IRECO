import simpy
from dataclasses import dataclass, field
from typing import List, Dict
import logging

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

@dataclass
class Train:
    train_id: str
    priority: int  # 1-5
    speed_kmh: float
    length_m: float = 420.0
    delay_minutes: float = 0.0
    train_type: str = 'express'

@dataclass
class SimulationResult:
    train_id: str
    total_delay: float
    events: List[Dict[str, float]]
    entry_time: float
    exit_time: float

@dataclass
class CorridorConfig:
    block_names: List[str]
    block_distances: List[float]
    block_speeds: List[float]
    loop_capacities: Dict[str, int]

def run_train_process(env: simpy.Environment, train: Train, corridor_blocks: List[simpy.PriorityResource], 
                      dispatch_decisions: Dict[str, Dict[str, float]], results: List[SimulationResult], config: CorridorConfig):
    """Simulates a train traversing a sequence of blocks."""
    events = []
    entry_time = env.now
    
    for i, block_res in enumerate(corridor_blocks):
        block_name = config.block_names[i]
        distance = config.block_distances[i]
        max_speed = min(train.speed_kmh, config.block_speeds[i])
        travel_time = (distance / max_speed) * 60  # in minutes
        
        # Apply hold decisions
        hold_time = dispatch_decisions.get(train.train_id, {}).get(block_name, 0.0)
        if hold_time > 0:
            yield env.timeout(hold_time)
            train.delay_minutes += hold_time
            events.append({"event": "hold", "block": block_name, "time": env.now, "duration": hold_time})
        
        req_time = env.now
        # Request block using priority (lower number is higher priority in SimPy)
        with block_res.request(priority=train.priority) as req:
            yield req
            wait_time = env.now - req_time
            if wait_time > 0:
                train.delay_minutes += wait_time
                events.append({"event": "wait", "block": block_name, "time": req_time, "duration": wait_time})
                
            events.append({"event": "enter", "block": block_name, "time": env.now})
            yield env.timeout(travel_time)
            events.append({"event": "exit", "block": block_name, "time": env.now})
            
    exit_time = env.now
    results.append(SimulationResult(
        train_id=train.train_id,
        total_delay=train.delay_minutes,
        events=events,
        entry_time=entry_time,
        exit_time=exit_time
    ))

def simulate_corridor(trains: List[Train], dispatch_decisions: Dict[str, Dict[str, float]], 
                      corridor_config: CorridorConfig, until: int = 360) -> List[SimulationResult]:
    """Sets up env and runs all train processes."""
    env = simpy.Environment()
    results: List[SimulationResult] = []
    
    # Create blocks as PriorityResources
    blocks = [simpy.PriorityResource(env, capacity=1) for _ in corridor_config.block_names]
    
    for train in trains:
        env.process(run_train_process(env, train, blocks, dispatch_decisions, results, corridor_config))
        
    env.run(until=until)
    return results

def compare_scenarios(baseline_decisions: Dict, optimized_decisions: Dict, trains: List[Train], config: CorridorConfig) -> Dict:
    """Runs two simulations and returns comparison dict with delay savings."""
    import copy
    trains_base = copy.deepcopy(trains)
    trains_opt = copy.deepcopy(trains)
    
    res_base = simulate_corridor(trains_base, baseline_decisions, config)
    res_opt = simulate_corridor(trains_opt, optimized_decisions, config)
    
    delay_base = sum(r.total_delay for r in res_base)
    delay_opt = sum(r.total_delay for r in res_opt)
    
    savings = delay_base - delay_opt
    pct_savings = (savings / delay_base * 100) if delay_base > 0 else 0.0
    
    return {
        "baseline_delay": delay_base,
        "optimized_delay": delay_opt,
        "savings_minutes": savings,
        "savings_percentage": pct_savings
    }
