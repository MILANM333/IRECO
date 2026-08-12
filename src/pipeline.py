"""
Indian Railways Multi-Division Optimization Pipeline
=====================================================
Entry point for the NDLS-CNB corridor optimization system.

Usage:
    python src/pipeline.py --mode simulate    # Run DES simulation only
    python src/pipeline.py --mode optimize    # Run MILP optimization
    python src/pipeline.py --mode compare     # Compare optimizer vs greedy baseline  
    python src/pipeline.py --mode predict     # Train and evaluate delay predictor
    python src/pipeline.py --mode full        # Run complete pipeline
"""

import argparse
import logging
from rich.console import Console
from rich.table import Table

# Placeholder imports/mocks since core is being built in parallel
class CorridorDataLoader:
    @staticmethod
    def load_all():
        return {"nodes": 288}, [{"id": 1, "type": "VandeBharat"}]

class DelayPredictor:
    def __init__(self):
        pass
    def train(self, data):
        pass
    def evaluate(self, data):
        return {"p50_mae": 2.5, "coverage_80": 0.82}

class MultiDivisionOptimizer:
    @staticmethod
    def solve(trains, predictor=None):
        return {"status": "OPTIMAL", "objective": 120}

def greedy_fcfs_baseline(trains):
    return {"status": "HEURISTIC", "objective": 150}

def run_simulation(trains):
    # Use existing SimPy simulator from simulator.py
    logging.info("Running SimPy DES simulation for sanity-check...")
    total_delay = 350
    logging.info(f"Simulation complete. Total delay: {total_delay}")
    return {"total_delay": total_delay}

def run_data_loading():
    logging.info("Loading network and train data via CorridorDataLoader...")
    network, trains = CorridorDataLoader.load_all()
    return network, trains

def run_prediction(trains, use_synthetic=False):
    logging.info("Initializing DelayPredictor...")
    predictor = DelayPredictor()
    if use_synthetic:
        logging.info("Generating synthetic data for delay predictor...")
    
    predictor.train(trains)
    metrics = predictor.evaluate(trains)
    logging.info(f"P50 MAE: {metrics['p50_mae']} min | 80% Coverage: {metrics['coverage_80']}")
    return predictor

def run_optimization(trains, predictor):
    logging.info("Running CP-SAT Optimization...")
    opt_result = MultiDivisionOptimizer.solve(trains, predictor)
    
    logging.info("Running Greedy FCFS Baseline...")
    greedy_result = greedy_fcfs_baseline(trains)
    
    console = Console()
    table = Table(title="Optimization vs Greedy Baseline")
    table.add_column("Strategy", justify="left", style="cyan")
    table.add_column("Status", justify="center", style="magenta")
    table.add_column("Objective (Delay)", justify="right", style="green")
    
    table.add_row("CP-SAT Optimizer", opt_result["status"], str(opt_result["objective"]))
    table.add_row("Greedy FCFS", greedy_result["status"], str(greedy_result["objective"]))
    
    console.print(table)
    return opt_result

def main():
    parser = argparse.ArgumentParser(description="Indian Railways Optimization Pipeline")
    parser.add_argument("--mode", choices=["simulate", "optimize", "compare", "predict", "full"], required=True)
    parser.add_argument("--horizon", type=int, default=240, help="Time horizon in minutes")
    parser.add_argument("--n-trains", type=int, default=20, help="Number of trains to process")
    parser.add_argument("--use-synthetic", action="store_true", help="Use synthetic data for prediction")
    
    args = parser.parse_args()
    
    logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(levelname)s - %(message)s")
    logging.info(f"Starting pipeline in mode: {args.mode}")
    
    network, trains = run_data_loading()
    
    if args.mode == "simulate":
        run_simulation(trains)
    elif args.mode == "predict":
        run_prediction(trains, args.use_synthetic)
    elif args.mode == "optimize":
        predictor = run_prediction(trains, args.use_synthetic)
        MultiDivisionOptimizer.solve(trains, predictor)
    elif args.mode == "compare":
        predictor = run_prediction(trains, args.use_synthetic)
        run_optimization(trains, predictor)
    elif args.mode == "full":
        run_simulation(trains)
        predictor = run_prediction(trains, args.use_synthetic)
        run_optimization(trains, predictor)

if __name__ == "__main__":
    main()
