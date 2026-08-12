import numpy as np
import pandas as pd
import xgboost as xgb
import joblib
from typing import Dict, List, Any

FEATURES = [
    'current_delay_min', 'section_load_ratio', 'freight_density',
    'time_to_next_loop_min', 'hour_sin', 'hour_cos', 'is_fog_season',
    'preceding_train_delay_min', 'buffer_time_min'
]
TARGET = 'arrival_delay_min'

class DelayPredictor:
    def __init__(self):
        # We define three XGBRegressor models for the P10, P50, and P90 quantiles.
        # XGBoost >= 2.0.0 supports 'reg:quantileerror' natively.
        base_params = {
            'n_estimators': 300,
            'max_depth': 5,
            'learning_rate': 0.08,
            'subsample': 0.8,
            'objective': 'reg:quantileerror'
        }
        self.model_p10 = xgb.XGBRegressor(**base_params, quantile_alpha=0.10)
        self.model_p50 = xgb.XGBRegressor(**base_params, quantile_alpha=0.50)
        self.model_p90 = xgb.XGBRegressor(**base_params, quantile_alpha=0.90)
        self.is_trained = False

    def train(self, df: pd.DataFrame) -> dict:
        X = df[FEATURES]
        y = df[TARGET]
        
        self.model_p10.fit(X, y)
        self.model_p50.fit(X, y)
        self.model_p90.fit(X, y)
        
        self.is_trained = True
        
        preds_p10 = self.model_p10.predict(X)
        preds_p50 = self.model_p50.predict(X)
        preds_p90 = self.model_p90.predict(X)
        
        mae_p50 = np.mean(np.abs(y - preds_p50))
        coverage = np.mean((y >= preds_p10) & (y <= preds_p90))
        
        return {
            'mae_p50': float(mae_p50),
            'coverage_80pct': float(coverage),
            'n_samples': len(df)
        }

    def predict(self, state: dict) -> dict:
        if not self.is_trained:
            raise ValueError("Models are not trained yet.")
            
        df = pd.DataFrame([state])
        X = df[FEATURES]
        
        p10 = float(self.model_p10.predict(X)[0])
        p50 = float(self.model_p50.predict(X)[0])
        p90 = float(self.model_p90.predict(X)[0])
        
        return {
            'p10': p10,
            'p50': p50,
            'p90': p90,
            'uncertainty': p90 - p10
        }

    def predict_batch(self, df: pd.DataFrame) -> pd.DataFrame:
        if not self.is_trained:
            raise ValueError("Models are not trained yet.")
            
        X = df[FEATURES]
        df_out = df.copy()
        
        df_out['p10'] = self.model_p10.predict(X)
        df_out['p50'] = self.model_p50.predict(X)
        df_out['p90'] = self.model_p90.predict(X)
        
        return df_out

    def is_uncertain(self, state: dict, threshold_min: float = 20.0) -> bool:
        preds = self.predict(state)
        return preds['uncertainty'] > threshold_min

    def save(self, path: str):
        joblib.dump({
            'model_p10': self.model_p10,
            'model_p50': self.model_p50,
            'model_p90': self.model_p90,
            'is_trained': self.is_trained
        }, path)

    def load(self, path: str):
        data = joblib.load(path)
        self.model_p10 = data['model_p10']
        self.model_p50 = data['model_p50']
        self.model_p90 = data['model_p90']
        self.is_trained = data['is_trained']

    def get_feature_importance(self) -> pd.DataFrame:
        if not self.is_trained:
            raise ValueError("Models are not trained yet.")
            
        importance = self.model_p50.feature_importances_
        return pd.DataFrame({
            'feature': FEATURES,
            'importance': importance
        }).sort_values('importance', ascending=False)

    @staticmethod
    def generate_synthetic_data(n_samples=50000) -> pd.DataFrame:
        np.random.seed(42)
        
        current_delay_min = np.random.exponential(scale=15.0, size=n_samples)
        section_load_ratio = np.random.uniform(0.1, 1.2, size=n_samples)
        freight_density = np.random.uniform(0.0, 0.5, size=n_samples)
        time_to_next_loop_min = np.random.uniform(2.0, 30.0, size=n_samples)
        hour_sin = np.sin(np.random.uniform(0, 2*np.pi, size=n_samples))
        hour_cos = np.cos(np.random.uniform(0, 2*np.pi, size=n_samples))
        is_fog_season = np.random.choice([0, 1], p=[0.7, 0.3], size=n_samples)
        preceding_train_delay_min = np.random.exponential(scale=10.0, size=n_samples)
        buffer_time_min = np.random.uniform(0.0, 15.0, size=n_samples)
        
        # Priority weights [1, 3, 5, 8, 10, 12] mapped randomly
        priorities = np.random.choice([1, 3, 5, 8, 10, 12], size=n_samples)
        
        base_delay = np.random.gamma(shape=2.1, scale=5.4, size=n_samples)
        
        fog_mask = (is_fog_season == 1) & (np.random.uniform(0, 1, size=n_samples) < 0.6)
        fog_multiplier = np.ones(n_samples)
        fog_multiplier[fog_mask] = 3.5
        
        congestion_term = section_load_ratio * np.random.uniform(5, 30, size=n_samples)
        
        priority_benefit = - (priorities / 2.0)
        priority_benefit = np.clip(priority_benefit, -15, 0)
        
        knock_on = np.zeros(n_samples)
        knock_mask = preceding_train_delay_min > 10
        knock_on[knock_mask] = np.random.uniform(0.3, 0.7, size=np.sum(knock_mask)) * preceding_train_delay_min[knock_mask]
        
        arrival_delay_min = np.maximum(0, base_delay * fog_multiplier + congestion_term + priority_benefit + knock_on)
        
        df = pd.DataFrame({
            'current_delay_min': current_delay_min,
            'section_load_ratio': section_load_ratio,
            'freight_density': freight_density,
            'time_to_next_loop_min': time_to_next_loop_min,
            'hour_sin': hour_sin,
            'hour_cos': hour_cos,
            'is_fog_season': is_fog_season,
            'preceding_train_delay_min': preceding_train_delay_min,
            'buffer_time_min': buffer_time_min,
            TARGET: arrival_delay_min
        })
        
        return df

if __name__ == '__main__':
    print("Generating synthetic data...")
    df_synthetic = DelayPredictor.generate_synthetic_data(n_samples=50000)
    
    predictor = DelayPredictor()
    print("Training Quantile Regression Models (P10, P50, P90)...")
    metrics = predictor.train(df_synthetic)
    
    print(f"\nTraining Metrics:")
    print(f"  Samples: {metrics['n_samples']}")
    print(f"  P50 MAE: {metrics['mae_p50']:.2f} min")
    print(f"  80% Interval Coverage: {metrics['coverage_80pct']*100:.1f}%")
    
    print("\nFeature Importances:")
    print(predictor.get_feature_importance().to_string(index=False))
    
    sample_state = df_synthetic[FEATURES].iloc[0].to_dict()
    print("\nSample Prediction:")
    preds = predictor.predict(sample_state)
    print(f"  Features: {sample_state}")
    print(f"  P10: {preds['p10']:.1f} min")
    print(f"  P50: {preds['p50']:.1f} min")
    print(f"  P90: {preds['p90']:.1f} min")
    print(f"  Uncertainty (P90-P10): {preds['uncertainty']:.1f} min")
    
    is_uncert = predictor.is_uncertain(sample_state, threshold_min=20.0)
    print(f"  Is Highly Uncertain (>20min)? {is_uncert}")
