"""The AI side: advice the bots can take or leave, always with a fallback.

The bots play fine on their own rules. The AI (the model on ai01, through Ollama) adds
judgment where it helps, in three places:

  plan      a party leader or a solo bot asks where to hunt next, given its level,
            its quest, its memory of each spot, and what it's seen go wrong
  chat      bots phrase their party and world chat in their own voice
  answer    you ask a question in party chat starting with "!ai"

Every answer is checked before use. A plan must name a real area that isn't far
above the bot's level; a chat line is cut to one short line with any leading command
character removed (game-master commands start with &). Anything else is thrown away
and the bot carries on with its own rules. The AI never moves, fights or trades.
"""
from __future__ import annotations

import json
import re
import urllib.request
from concurrent.futures import ThreadPoolExecutor

from . import catalog as K


def clean_line(text, limit: int) -> str:
    """One printable line, no leading command characters, at most `limit` characters."""
    text = re.sub(r"[\x00-\x1f\x7f]+", " ", str(text or ""))
    text = re.sub(r"\s+", " ", text).strip().strip('"')
    text = text.lstrip("&/!#%@.")
    return text[:limit].strip()


def validate_plan(raw, level: float) -> tuple[str, str]:
    if not isinstance(raw, dict):
        raise ValueError("the answer isn't a JSON object")
    area = raw.get("area")
    if area not in K.AREAS:
        raise ValueError(f"unknown area {area!r}")
    lo, hi = K.area_levels(area)
    if lo > level + 6:
        raise ValueError(f"{area} (levels {lo}-{hi}) is too dangerous at level {level:.0f}")
    return area, clean_line(raw.get("reason", "the AI's pick"), 100)


SYSTEM_PLAN = """You advise a bot playing the game Tales of Pirates. Pick the hunting area
where it (and its party, if any) should go next. Prefer an area whose monster levels are
close to the party's level (a bit above is fine for a party of 3 or more), an area with
monsters or drops its class quest needs, and areas where it earned more experience per
minute before. Avoid areas where it died recently, and crowded ones.
Reply with JSON only: {"area": one of the listed names, "reason": a few words}."""

SYSTEM_CHAT = """You write one line of in-game chat for a player in the online game
Tales of Pirates. Keep the meaning of the draft, make it sound like a real player with
the given personality, under 70 characters, no emoji, no quotes. Reply with the line only."""

SYSTEM_ANSWER = """You help a player of the game Tales of Pirates, in party chat.
Answer in one short sentence (under 120 characters), using only the facts given.
If the facts don't cover the question, say you don't know. Plain text only."""


class Ollama:
    """Ollama's chat API. On ai01 that's http://127.0.0.1:11434."""

    def __init__(self, url="http://127.0.0.1:11434", model="llama3.2:3b", timeout=90.0):
        self.url, self.model, self.timeout = url.rstrip("/"), model, timeout

    def _post(self, path, payload):
        req = urllib.request.Request(self.url + path, data=json.dumps(payload).encode(),
                                     headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=self.timeout) as r:
            return json.loads(r.read())

    def require_model(self) -> list[str]:
        """Return installed model names, or raise when this agent cannot use its model."""
        req = urllib.request.Request(self.url + "/api/tags")
        with urllib.request.urlopen(req, timeout=min(self.timeout, 8.0)) as r:
            payload = json.loads(r.read())
        names = sorted({str(m.get("name") or m.get("model") or "")
                        for m in payload.get("models", []) if isinstance(m, dict)})
        if self.model not in names:
            raise RuntimeError(f"Ollama is reachable, but model {self.model!r} is not installed; "
                               f"available models: {', '.join(names) or '(none)'}")
        return names

    def chat(self, system, user, schema=None, max_tokens=120, temperature=0.3) -> str:
        payload = {"model": self.model, "stream": False, "keep_alive": "30m",
                   "options": {"temperature": temperature, "num_predict": max_tokens},
                   "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}]}
        if schema is not None:
            payload["format"] = schema
        return self._post("/api/chat", payload)["message"]["content"]


class Advisor:
    """Rate-limited, checked advice. Without a model (ollama=None) it only answers questions by rules."""

    def __init__(self, ollama: Ollama | None = None, plan_every=180.0, chat_share=0.3, blocking=True, log=None):
        self.ai, self.plan_every, self.chat_share = ollama, plan_every, chat_share
        self.blocking, self.log = blocking, (log or (lambda t, s: None))
        self.pool = None if blocking else ThreadPoolExecutor(max_workers=1)
        self.pending: dict = {}
        self.last_plan: dict[str, float] = {}
        self.asked = self.used = self.rejected = self.failed = 0
        self._n = 0

    # run now (simulator) or in the background (real game); never raises
    def _run(self, key, fn):
        if self.blocking:
            try:
                return fn()
            except Exception as e:
                self.failed += 1
                return e
        fut = self.pending.get(key)
        if fut is None:
            self.pending[key] = self.pool.submit(fn)
            return None
        if not fut.done():
            return None
        del self.pending[key]
        try:
            return fut.result()
        except Exception as e:
            self.failed += 1
            return e

    def plan(self, bot, me, friends, t):
        if self.ai is None or t - self.last_plan.get(bot.name, -1e9) < self.plan_every:
            return None
        self.last_plan[bot.name] = t
        party = [me] + list(friends)
        level = sum(p.level for p in party) / len(party)
        facts = {
            "bot": {"name": bot.name, "class": me.job, "level": me.level, "class_path": bot.path,
                    "quest_needs": bot.items.quest_needs(me),
                    "quest_kills_left": ({m: n - me.quest["kills"].get(m, 0) for m, n in me.quest["need_kills"].items()}
                                         if me.quest else {})},
            "party": {"size": len(party), "average_level": round(level, 1),
                      "classes": [p.job for p in party]},
            "areas": [{"name": a, "levels": "%d-%d" % K.area_levels(a), "monsters": list(K.AREAS[a][3]),
                       "drops": sorted({d for m in K.AREAS[a][3] for d, _ in K.MONSTERS[m].drops}),
                       "exp_per_min_before": round(bot.memory.rate[a]) if a in bot.memory.rate else None,
                       "deaths_recently": bot.memory.recent_deaths(a, t),
                       "players_there": bot.society.crowd(a, me.party_id) if bot.society else 0}
                      for a in K.AREAS],
        }
        schema = {"type": "object", "properties": {"area": {"type": "string", "enum": list(K.AREAS)},
                                                    "reason": {"type": "string"}}, "required": ["area", "reason"]}
        self.asked += 1
        raw = self._run(("plan", bot.name), lambda: json.loads(self.ai.chat(SYSTEM_PLAN, json.dumps(facts), schema)))
        if raw is None or isinstance(raw, Exception):
            return None
        try:
            area, reason = validate_plan(raw, level)
        except ValueError as e:
            self.rejected += 1
            self.log(t, f"AI plan for {bot.name} rejected: {e}")
            return None
        self.used += 1
        return area, f"AI: {reason}"

    def chat_line(self, bot, draft, t):
        """Rewrite a chat line in the bot's voice, now and then (it costs model time)."""
        self._n += 1
        if self.ai is None or (self._n % max(1, round(1 / max(self.chat_share, 0.01)))) != 0:
            return None
        p = bot.p
        persona = (f"caution {p.caution:.1f}, aggression {p.aggression:.1f}, sociability {p.sociability:.1f}, "
                   f"greed {p.greed:.1f}")
        out = self._run(("chat", bot.name), lambda: self.ai.chat(SYSTEM_CHAT, f"Personality: {persona}\nDraft: {draft}",
                                                                 max_tokens=40, temperature=0.8))
        if out is None or isinstance(out, Exception):
            return None
        line = clean_line(out, 70)
        return line or None

    def answer(self, question, facts, t):
        q = question.lower()
        rules = self._rules_answer(q, facts)
        if self.ai is None:
            return rules
        out = self._run(("answer", question), lambda: self.ai.chat(
            SYSTEM_ANSWER, "Facts:\n" + json.dumps(facts) + "\n\nQuestion: " + clean_line(question, 200), max_tokens=80))
        if out is None or isinstance(out, Exception):
            return rules
        return clean_line(out, 120) or rules

    @staticmethod
    def _rules_answer(q, facts):
        you = facts.get("you", {})
        lvl = you.get("level") or 1
        if any(w in q for w in ("hunt", "where", "farm", "level")):
            fits = [a for a in K.AREAS if K.area_levels(a)[0] <= lvl + 1 <= K.area_levels(a)[1] + 1]
            area = fits[0] if fits else min(K.AREAS, key=lambda a: abs(sum(K.area_levels(a)) / 2 - lvl))
            lo, hi = K.area_levels(area)
            return f"At level {lvl}, try {area} (levels {lo}-{hi})."
        if any(w in q for w in ("town", "potion", "restock")):
            low = [b["name"] for b in facts.get("party", []) if b.get("potions", 99) < 3]
            return f"{', '.join(low)} need potions." if low else "We're fine on potions for now."
        if "quest" in q or "class" in q:
            return " ".join(f"{b['name']}: {b['quest']}." for b in facts.get("party", []) if b.get("quest")) or "No class quests right now."
        return "Not sure; ask me about hunting spots, potions or class quests."
