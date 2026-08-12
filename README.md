# RailSystem

A comprehensive system for modeling, simulating, and optimizing railway networks.

## Architecture Overview

```text
+-------------------+       +-------------------+       +-------------------+
|   Data Ingestion  | ----> |   Graph Builder   | ----> |     Simulator     |
| (GeoJSON, OSM,    |       | (NetworkX Graph)  |       | (SimPy Engine)    |
|  Schedules, Logs) |       +-------------------+       +--------+----------+
+-------------------+                                            |
                                                                 v
+-------------------+       +-------------------+       +-------------------+
|   ML Predictors   | <---- | Feature Engine    | <---- |     Optimizer     |
| (XGBoost, PPO)    |       | (Pandas Pipeline) |       | (OR-Tools CP-SAT) |
+-------------------+       +-------------------+       +-------------------+
```

## Setup Instructions

1. Clone the repository.
2. Install dependencies:
   ```bash
   pip install -r requirements.txt
   ```
3. Run data ingestion:
   ```bash
   python src/ingest_data.py
   ```

## Modules

- `src/ingest_data.py`: Handles fetching data from external APIs and parsing CSV/GeoJSON files.
- `src/build_graph.py`: Builds a track network graph using NetworkX.
- `src/simulator.py`: SimPy-based discrete-event simulator for evaluating train schedules and delays.
- `src/optimizer.py`: OR-Tools CP-SAT model for minimizing weighted train delays.
- `src/ml/delay_predictor.py`: XGBoost model for predicting arrival delays.
- `src/ml/rl_dispatcher.py`: Reinforcement Learning (PPO) agent for dynamic dispatching.
- `src/ml/feature_engineering.py`: Pandas pipeline for computing congestion and temporal features.

## Quick Start

```python
from src.optimizer import TrainSlot, solve_train_dispatch

trains = [
    TrainSlot("T1", 5, 0, 10),
    TrainSlot("T2", 1, 1, 15)
]

res = solve_train_dispatch(trains, headway=3)
print(res)
```

## Data Sources
- DataMeet GitHub (Stations & Schedules)
- OpenStreetMap / Geofabrik
- NTES (National Train Enquiry System)
- Kaggle Indian Railways Delay Logs

## Contributing
Contributions are welcome! Please ensure all tests pass (`pytest tests/`) before submitting a PR.
