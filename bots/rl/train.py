"""Train and inspect an offline combat policy; never connects to GateServer."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from stable_baselines3 import PPO
from stable_baselines3.common.env_checker import check_env

from topbots.knowledge import GameKnowledge
from .env import TalesCombatEnv


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--steps", type=int, default=2048)
    parser.add_argument("--seed", type=int, default=1)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--resource-dir", type=Path,
                        help="Go-Live GameServer resource folder for source-backed progression facts")
    args = parser.parse_args()
    if args.steps < 1:
        parser.error("--steps must be positive")
    knowledge = GameKnowledge.load(args.resource_dir) if args.resource_dir else None
    args.out.mkdir(parents=True, exist_ok=True)
    env = TalesCombatEnv(knowledge=knowledge)
    check_env(env, warn=True)
    model = PPO("MlpPolicy", env, n_steps=64, batch_size=32, seed=args.seed,
                tensorboard_log=str(args.out / "tensorboard"), device="cpu", verbose=0)
    model.learn(total_timesteps=args.steps, tb_log_name="combat")
    model.save(str(args.out / "combat_policy"))
    obs, _ = env.reset(seed=args.seed + 1)
    total, decisions = 0.0, []
    for _ in range(128):
        action, _ = model.predict(obs, deterministic=True)
        obs, reward, terminated, truncated, info = env.step(int(action))
        total += reward
        decisions.append(int(action))
        if terminated or truncated:
            break
    report = {"source": "approximate_simulator", "trained_steps": args.steps,
              "evaluation_reward": round(total, 3), "evaluation_actions": decisions,
              "evaluation_level": info["level"], "evaluation_kills": info["kills"],
              "resource_facts_loaded": bool(knowledge),
              "resource_counts": {"skills": len(knowledge.skills), "books": len(knowledge.books),
                                  "chests": len(knowledge.chests), "promotions": len(knowledge.promotions)}
              if knowledge else {}, "live_ready": False}
    (args.out / "evaluation.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps({k: v for k, v in report.items() if k != "evaluation_actions"}, indent=2))
    env.close()


if __name__ == "__main__":
    main()
