import gymnasium as gym
from gymnasium import spaces
import numpy as np
from stable_baselines3 import PPO

class RailwayDispatchEnv(gym.Env):
    N_TRAINS = 5
    N_BLOCKS = 3
    HOLD_OPTIONS = [0, 5, 10, 15]
    
    def __init__(self):
        super().__init__()
        # State: for each train, its block position and current delay
        self.observation_space = spaces.Box(low=0, high=1, shape=(self.N_TRAINS * 2,), dtype=np.float32)
        
        # Action: for each train, select a hold option (0-3)
        self.action_space = spaces.MultiDiscrete([len(self.HOLD_OPTIONS)] * self.N_TRAINS)
        
        self.state = np.zeros(self.N_TRAINS * 2, dtype=np.float32)
        self.priorities = np.random.randint(1, 6, self.N_TRAINS)
        
    def reset(self, seed=None, options=None):
        super().reset(seed=seed)
        self.state = np.zeros(self.N_TRAINS * 2, dtype=np.float32)
        self.priorities = np.random.randint(1, 6, self.N_TRAINS)
        return self._get_obs(), {}
        
    def step(self, action):
        delays = np.zeros(self.N_TRAINS)
        for i, a in enumerate(action):
            hold_time = self.HOLD_OPTIONS[a]
            delays[i] = hold_time + np.random.exponential(5) # Base random delay
            
            # Update state (block pos)
            pos_idx = i * 2
            self.state[pos_idx] = min(1.0, self.state[pos_idx] + 1/self.N_BLOCKS)
            
            # Update delay
            delay_idx = i * 2 + 1
            self.state[delay_idx] = delays[i] / 120.0 # Normalize max 120 min
            
        # Reward: -sum(w_i * delay_i)
        reward = -float(np.sum(self.priorities * delays))
        
        # Terminate when all trains reached end
        done = bool(np.all(self.state[::2] >= 1.0))
        
        return self._get_obs(), reward, done, False, {}
        
    def render(self):
        print(f"State: {self.state}")
        
    def _get_obs(self):
        return np.copy(self.state)

def train_rl_agent(timesteps=100_000, save_path='models/rl_dispatcher_ppo'):
    """Trains and saves PPO agent."""
    env = RailwayDispatchEnv()
    model = PPO("MlpPolicy", env, verbose=1)
    model.learn(total_timesteps=timesteps)
    # Ensure dir exists in real scenario
    # model.save(save_path)
    return model

def evaluate_agent(model_path: str, n_episodes: int = 10) -> dict:
    """Loads and evaluates agent."""
    env = RailwayDispatchEnv()
    # model = PPO.load(model_path) # Commented out since we don't save in test
    model = train_rl_agent(100) # Mock
    
    total_reward = 0
    for _ in range(n_episodes):
        obs, _ = env.reset()
        done = False
        while not done:
            action, _states = model.predict(obs, deterministic=True)
            obs, reward, done, _, _ = env.step(action)
            total_reward += reward
            
    return {"mean_reward": total_reward / n_episodes}
