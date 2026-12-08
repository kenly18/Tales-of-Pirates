"""Seeded offline stress comparison; never connects to the live server."""
from __future__ import annotations

import argparse
import json
import random
from pathlib import Path

from stable_baselines3 import PPO

from topbots.player import Personality, Player
from topbots.knowledge import GameKnowledge
from .env import SCENARIOS, TalesCombatEnv


def episode(scenario: str, seed: int, steps: int, model=None, knowledge=None) -> dict:
    env = TalesCombatEnv(max_steps=steps, knowledge=knowledge)
    obs, _ = env.reset(seed=seed, options={"scenario": scenario})
    char = env.conn.c
    start_level, start_xp = char.level, char.xp
    invalid = idle = 0
    player = None if model is not None else Player(
        char.name, char.model, ["Swordsman"], env.conn, Personality(), random.Random(seed))
    for _ in range(steps):
        if model is not None:
            action, _ = model.predict(obs, deterministic=True)
            obs, _, terminated, truncated, info = env.step(int(action))
            invalid += not info["valid_action"]
            idle += int(action) == 1 and not info["valid_action"]
        else:
            player.step(env.world.t)
            env.world.tick()
            terminated = char.dead or char.level >= 3
            truncated = env.world.t >= steps
        if terminated or truncated:
            break
    result = {"scenario": scenario, "seed": seed, "controller": "ppo_shadow" if model else "legacy_sim_player",
              "steps": int(env.world.t), "kills": env.world.kills, "level_gain": char.level - start_level,
              "xp_counter_delta": char.xp - start_xp, "died": bool(char.dead),
              "invalid_actions": invalid, "invalid_attacks": idle}
    env.close()
    return result


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", type=Path, required=True)
    parser.add_argument("--seeds", type=int, default=20)
    parser.add_argument("--steps", type=int, default=128)
    parser.add_argument("--resource-dir", type=Path, help="current Go-Live GameServer resource folder")
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    if args.seeds < 1 or args.steps < 1:
        parser.error("seeds and steps must be positive")
    model = PPO.load(str(args.model), device="cpu")
    knowledge = GameKnowledge.load(args.resource_dir) if args.resource_dir else None
    rows = [episode(scenario, seed, args.steps, policy, knowledge)
            for scenario in SCENARIOS for seed in range(args.seeds)
            for policy in (None, model)]
    summary = []
    for scenario in SCENARIOS:
        for controller in ("legacy_sim_player", "ppo_shadow"):
            group = [r for r in rows if r["scenario"] == scenario and r["controller"] == controller]
            summary.append({"scenario": scenario, "controller": controller, "episodes": len(group),
                            "kills": sum(r["kills"] for r in group),
                            "level_gains": sum(r["level_gain"] for r in group),
                            "deaths": sum(r["died"] for r in group),
                            "invalid_actions": sum(r["invalid_actions"] for r in group),
                            "invalid_attacks": sum(r["invalid_attacks"] for r in group)})
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps({"source": "approximate_simulator", "baseline": "legacy simulator Player, not live LiveCharacter",
                                    "server_resource_facts_loaded": knowledge is not None,
                                    "summary": summary, "episodes": rows}, indent=2), encoding="utf-8")
    for row in summary:
        print(f"{row['scenario']:16} {row['controller']:18} kills={row['kills']:3} "
              f"levels={row['level_gains']:2} deaths={row['deaths']:2} invalid={row['invalid_actions']:4}")


if __name__ == "__main__":
    main()
