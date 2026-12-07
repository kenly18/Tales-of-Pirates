"""The AI plays the character (owner decision D-S6, 2026-12-06; ONE-BOT-PLAN.md C8).

Who does what:

  body  (live_character.py)  moves, fights, eats, revives and runs its errands. Its reflexes
                             never wait for the AI.
  mind  (mind.py)            lists what the character can do right now; every option on
                             that menu is possible and safe. It plays on its own whenever the
                             AI is off, slow or wrong, as it always has.
  AI    (this module)        picks one option, the way a player chooses, gives a few words
                             of reason and may add one short line to say.

The prompt is short on purpose: one system text shared by every character (so the server
can reuse it) plus a few hundred tokens about this character and its menu. The answer is
a letter, a reason and an optional line: about 20-40 tokens. That is what makes one
decision take about a second on a GPU, instead of the old planner's 6,000-token prompt.

An answer is used only if it comes back in time and its option is still on a fresh menu
(the world moves on while the model thinks); otherwise the mind's own choice stands and
the miss is logged. Nothing is retried: the next decision point asks again.
"""
from __future__ import annotations

import hashlib
import json
import random
import re
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import datetime, timezone

from .brain import clean_line
from .mind import AI_CHOICE_ACTIVITIES

# How long a pick holds before the AI is asked again anyway (it can pick the same thing).
HOLD = {"hunt": 600.0, "explore": 300.0, "town": 180.0, "rest": 240.0, "socialize": 600.0}
MAX_SPOTS = 3             # other grounds offered besides the current one
MAX_INVITES = 2
MAX_OPTIONS = 10
ANSWER_TOKENS = 60        # a letter, a few words and maybe a short line
RETRY_AFTER = 30.0        # after a miss, the mind plays on this long before the AI is asked again
FALLBACK_LOG_EVERY = 60.0
SAY_BLOCK = re.compile(r"(https?:|www\.|\.com\b|\.net\b|\bgold\b|\baccount|\bpassword|\bpw\b|\blogin)", re.I)

SYSTEM = """You play one character in the online game Tales of Pirates, the way a real player would.
Each turn you get the character's situation and a short menu. Every option on the menu is possible
and safe right now; the game itself walks, fights, eats and heals for you.
Choose what this character would do next, true to its personality, its memories and how things are
going: real experience over idling, a party when it helps, town only when there is a reason.
Reply with JSON only: {"pick": "<menu letter>", "why": "<at most 8 words>", "say": "<one chat line or empty>"}.
Leave "say" empty most of the time. When the character does speak, sound like a player: under
60 characters, no quotes, never about gold, items or accounts."""


@dataclass
class Option:
    kind: str                 # hunt | explore | town | rest | socialize | seek_party | leave_party
    label: str                #   | accept_invite | decline_invite
    spot: str | None = None
    who: str | None = None
    id: str = ""

    @property
    def key(self) -> tuple:
        return self.kind, self.spot or "", (self.who or "").casefold()


# ---------------------------------------------------------------- what the AI sees
def _slots(n: int) -> str:
    return f"{n} slot" + ("" if n == 1 else "s")


def personality(p) -> str:
    words = []
    for value, high, low in ((p.caution, "cautious", "reckless"), (p.aggression, "bold", "timid"),
                             (p.social, "social", "a loner"),
                             (p.achievement, "driven to level up", "relaxed about levels"),
                             (p.immersion, "curious", "a homebody"), (p.patience, "patient", "restless"),
                             (p.chattiness, "talkative", "quiet")):
        if value >= 0.7:
            words.append(("very " if value >= 0.85 else "") + high)
        elif value <= 0.3:
            words.append(low)
    return ", ".join(words) or "an easy-going, middle-of-the-road player"


def _spot_facts(mind, sit, spot) -> str:
    bits = [f"{spot.monster} lv{spot.level} at {spot.key}"]
    if spot.distance > 600:
        bits.append(f"{int(round(spot.distance, -2)):,} away")
    mem = mind.memory.spots.get(spot.key)
    if mem is not None and mem.seconds > 60:
        bits.append(f"{mem.xp_per_min():.0f} xp/min before")
    elif mem is None or mem.visits == 0:
        bits.append("never been")
    deaths = mind.memory.recent_deaths(spot.key, sit.wall)
    if deaths:
        bits.append(f"died here {deaths}x lately")
    if spot.others_there:
        bits.append(f"{spot.others_there} other players there")
    if mind.crowded.get(spot.key, 0.0) > sit.now:
        bits.append("nothing free there last time")
    if mind.bored.get(spot.key, 0.0) > sit.now:
        bits.append("been there a long while")
    return ", ".join(bits)


def build_menu(mind, sit, invites=()) -> list[Option]:
    """What this character can do right now. Every option passes the same checks as the
    mind's own choices: the level phase, Forsaken City entry, the weakest member's level
    (+3, IntentBox's rule) and grounds it couldn't reach."""
    weakest = mind.safe_level(sit)

    def allowed(spot) -> bool:
        return (mind.score_spot(spot, sit)[0] > -1e9 and spot.level <= weakest + 3
                and mind.unreachable.get(spot.key, 0.0) <= sit.now)

    opts: list[Option] = []
    if sit.party and sit.party_spot:
        spot = next((s for s in sit.spots if s.key == sit.party_spot), None)
        if spot is not None and allowed(spot):
            verb = "keep hunting with my party" if sit.current_spot == spot.key else "hunt with my party"
            opts.append(Option("hunt", f"{verb}: {_spot_facts(mind, sit, spot)}", spot=spot.key))
    else:
        ranked = sorted(((mind.score_spot(s, sit)[0], s) for s in sit.spots if allowed(s)),
                        key=lambda r: -r[0])
        cur = mind.current
        heading = cur.spot if cur is not None and cur.activity == "hunt" else None
        here_key = heading or sit.current_spot
        here = next((s for _, s in ranked if s.key == here_key), None)
        if here is not None:
            verb = "keep hunting here" if sit.current_spot == here.key else "keep going to"
            opts.append(Option("hunt", f"{verb}: {_spot_facts(mind, sit, here)}", spot=here.key))
        for _, s in [r for r in ranked if r[1] is not here][:MAX_SPOTS]:
            opts.append(Option("hunt", f"hunt {_spot_facts(mind, sit, s)}", spot=s.key))
        offered = {o.spot for o in opts}
        unseen = [s for _, s in ranked if s.key not in mind.memory.spots and s.key not in offered]
        if unseen:
            s = unseen[0]
            opts.append(Option("explore", f"explore the {s.monster} ground I've never seen "
                                          f"({_spot_facts(mind, sit, s)})", spot=s.key))
    errands = []
    if sit.bag_free is not None and sit.bag_free <= 3:
        errands.append(f"bag nearly full ({_slots(sit.bag_free)} free)")
    if sit.potions <= 0 and sit.level >= 5:
        errands.append("out of healing items")
    if errands and not sit.in_town:
        opts.append(Option("town", "go to town: " + ", ".join(errands)))
    if not sit.threats and (sit.hp_pct < 90 or sit.sp_pct < 40):
        opts.append(Option("rest", f"sit down and rest (HP {sit.hp_pct:.0f}%, SP {sit.sp_pct:.0f}%)"))
    if not sit.party and sit.session_minutes > 45:
        opts.append(Option("socialize", f"take it easy in town for a while "
                                        f"(playing for {sit.session_minutes:.0f} min)"))
    invites = list(invites)[:MAX_INVITES]
    for name, level, job in invites:
        who = f"{name}, " + (f"lv{level} " if level else "") + (job or "player")
        opts.append(Option("accept_invite", f"join the party {who} invited me to", who=name))
        opts.append(Option("decline_invite", f"turn down {name}'s party invite", who=name))
    if sit.party:
        leave, why = mind.wants_to_leave(sit)
        opts.append(Option("leave_party", "leave the party" + (f" ({why})" if leave else "")))
    elif sit.level >= 3 and not invites:
        opts.append(Option("seek_party", f"look for a party (alone for {sit.minutes_alone:.0f} min)"))
    opts = opts[:MAX_OPTIONS]
    for i, o in enumerate(opts):
        o.id = "ABCDEFGHIJKL"[i]
    return opts


def describe(mind, sit) -> str:
    """Who I am and how it's going, in a few lines."""
    bag = f", {_slots(sit.bag_free)} free in the bag" if sit.bag_free is not None else ""
    lines = [f"Me: {sit.name}, level {sit.level} {sit.job or 'Newbie'}, HP {sit.hp_pct:.0f}%, "
             f"SP {sit.sp_pct:.0f}%, {sit.potions} healing items{bag}, {sit.gold:,} gold, map {sit.map_name}.",
             f"Personality: {personality(mind.p)}."]
    if sit.party:
        lines.append("Party: " + ", ".join(f"{m.name} (lv{m.level}, {m.hp_pct:.0f}% HP)"
                                           for m in sit.party[:5]) + ".")
    else:
        lines.append(f"Party: none (alone for {sit.minutes_alone:.0f} min).")
    cur = mind.current
    if cur is not None:
        doing = f"Now: {cur.activity}" + (f" at {cur.spot}" if cur.spot else "")
        doing += f" for {max(0.0, sit.now - mind.since) / 60:.0f} min"
        mem = mind.memory.spots.get(cur.spot) if cur.spot else None
        if mem is not None and mem.seconds > 60:
            doing += f", {mem.xp_per_min():.0f} xp/min here"
        lines.append(doing + ".")
    goals = [f"{g.get('kind')} {g.get('value')}".strip() + f" ({g.get('source')})"
             for g in mind.goals(sit.now)][:3]
    if goals:
        lines.append("Goals: " + "; ".join(clean_line(g, 60) for g in goals) + ".")
    if mind.memory.spots:
        best = max(mind.memory.spots.items(), key=lambda kv: kv[1].xp_per_min())
        if best[1].seconds > 60:
            lines.append(f"Best ground so far: {best[0]} ({best[1].xp_per_min():.0f} xp/min).")
    recent = [clean_line(e.get("text", ""), 80) for e in mind.memory.events[-3:]]
    if recent:
        lines.append("Recent: " + "; ".join(r for r in recent if r) + ".")
    return "\n".join(lines)


def render(me_text: str, menu: list[Option]) -> str:
    return me_text + "\nMenu:\n" + "\n".join(f"{o.id}) {o.label}" for o in menu) + "\nPick one letter."


def schema(menu: list[Option]) -> dict:
    return {"type": "object",
            "properties": {"pick": {"type": "string", "enum": [o.id for o in menu]},
                           "why": {"type": "string", "maxLength": 60},
                           "say": {"type": "string", "maxLength": 80}},
            "required": ["pick", "why", "say"]}


def parse(text: str, menu: list[Option]) -> tuple[Option, str, str]:
    """The picked option, a short reason and a safe line to say (or "")."""
    found = re.search(r"\{.*\}", str(text or ""), re.S)
    if not found:
        raise ValueError("no JSON object in the answer")
    raw = json.loads(found.group(0))
    if not isinstance(raw, dict):
        raise ValueError("the answer isn't a JSON object")
    pick = str(raw.get("pick", "")).strip().upper().strip("()").strip()
    option = next((o for o in menu if o.id == pick), None)
    if option is None:
        raise ValueError(f"pick {raw.get('pick')!r} is not on the menu")
    why = clean_line(raw.get("why", ""), 60) or "my choice"
    say = clean_line(raw.get("say", ""), 80)
    if say and SAY_BLOCK.search(say):
        say = ""
    return option, why, say


# ---------------------------------------------------------------- asking, in the background
@dataclass
class _Ask:
    future: object
    asked_at: float               # the runner's clock
    menu: list
    trigger: str
    sent: float = 0.0             # time.monotonic() when sent; the answer carries when it came back


class AIPlayer:
    """Asks each character's AI at its decision points and applies the pick.

    The same interface as manager.LlamaPlanner, so run_world.py can use either
    ([manager] ai_mode = "plays" or "advises").
    """

    def __init__(self, ai, answer_within: float = 5.0, rethink_seconds: float = 60.0,
                 max_workers: int = 4, min_gap: float = 6.0, log=print, events=None,
                 character_names=()):
        if answer_within <= 0 or rethink_seconds <= 0:
            raise ValueError("ai_answer_within and ai_rethink_seconds must be positive")
        if max_workers < 1:
            raise ValueError("planner_workers must be positive")
        self.ai = ai
        self.every = rethink_seconds
        self.answer_within = answer_within
        self.min_gap = min_gap
        self.log = log
        self.events = events
        self.max_workers = max_workers
        self.pool = ThreadPoolExecutor(max_workers=max_workers)
        self.character_names = tuple(character_names)
        self.pending: dict[str, _Ask] = {}
        self.next_at: dict[str, float] = {}
        self.last_ask: dict[str, float] = {}
        self.retry_at: dict[str, float] = {}
        self.signature: dict[str, tuple] = {}
        self.session_started_at: dict[str, float] = {}
        self.last_success_by_character: dict[str, float] = {}
        self.last_fallback_log: dict[str, float] = {}
        self.seq: dict[str, int] = {}
        self.counts: Counter = Counter()        # picks, late, error, stale
        self.last_error = ""
        self.last_success_at = time.monotonic()

    # ---- the LlamaPlanner interface ----
    def mark_online(self, name: str, now: float) -> None:
        self.mark_offline(name)
        self.session_started_at[name] = now

    def mark_offline(self, name: str) -> None:
        ask = self.pending.pop(name, None)
        if ask is not None:
            ask.future.cancel()
        for d in (self.session_started_at, self.last_success_by_character, self.next_at,
                  self.last_ask, self.retry_at, self.signature):
            d.pop(name, None)

    def has_plan(self, name: str, now: float) -> bool:
        return name in self.last_success_by_character

    def stale_characters(self, names, now: float, started_at: float) -> list[str]:
        """Characters whose AI has never answered usefully, or not for a while."""
        initial_grace = max(300.0, 4 * self.every)
        stale_after = max(180.0, 3 * self.every)
        stale = []
        for name in names:
            success = self.last_success_by_character.get(name)
            if success is None:
                if now - self.session_started_at.get(name, started_at) > initial_grace:
                    stale.append(name)
            elif now - success > stale_after:
                stale.append(name)
        return stale

    def close(self) -> None:
        self.pool.shutdown(wait=False, cancel_futures=True)

    def share(self) -> float | None:
        """Of the AI's decision points, the share the AI decided (the C8 gate is 90%)."""
        asked = self.counts["picks"] + self.counts["late"] + self.counts["error"] + self.counts["stale"]
        return self.counts["picks"] / asked if asked else None

    # ---- every tick ----
    def step(self, now: float, ch, box, areas=None) -> None:
        name = ch.name
        self.session_started_at.setdefault(name, now)
        ask = self.pending.get(name)
        if ask is not None:
            late = now - ask.asked_at > self.answer_within
            if not ask.future.done():
                if late:
                    ask.future.cancel()
                    del self.pending[name]
                    self._fallback(ch, now, "late", f"no answer within {self.answer_within:g}s")
                else:
                    self._status(ch, pending=True, trigger=ask.trigger)
                return
            del self.pending[name]
            try:
                text, stats, answered = ask.future.result()
            except Exception as exc:                # a model or network problem never stops play
                self.last_error = str(exc)[:200]
                self._fallback(ch, now, "error", self.last_error)
                return
            # Judge lateness by when the answer really came back, not by when this loop got
            # round to it (with 50 characters one pass of the loop can take a second).
            waited = answered - ask.sent
            if waited > self.answer_within:
                self._fallback(ch, now, "late", f"answered after {waited:.1f}s")
                return
            try:
                option, why, say = parse(text, ask.menu)
            except Exception as exc:                # a model or network problem never stops play
                self.last_error = str(exc)[:200]
                self._fallback(ch, now, "error", self.last_error)
                return
            self._apply(ch, box, now, ask, option, why, say, stats, waited)
            return
        if now < self.retry_at.get(name, 0.0) and ch.conn.invites():
            ch._handle_invites(now)                  # the AI just missed: the mind answers invites
        trigger = self._trigger(ch, now)
        if not trigger:
            return
        if len(self.pending) >= self.max_workers * 2:
            self._status(ch, pending=True, queued=True, trigger=trigger)
            return
        me = ch.conn.me()
        if me.dead or (ch.decision is not None and ch.decision.activity == "retreat"):
            return                                   # the body is busy staying alive
        sit = ch.situation(now)
        menu = build_menu(ch.mind, sit, self._invites(ch))
        self.last_ask[name] = now
        self.signature[name] = self._signature(ch)
        self.next_at[name] = now + self.every * random.uniform(0.9, 1.1)
        if len(menu) < 2:
            return                                   # nothing to choose between
        user = render(describe(ch.mind, sit), menu)
        future = self.pool.submit(self._ask_model, user, schema(menu))
        self.pending[name] = _Ask(future, now, menu, trigger, sent=time.monotonic())
        self._status(ch, pending=True, trigger=trigger)

    # ---- helpers ----
    def _ask_model(self, user: str, answer_schema: dict):
        text, stats = self.ai.chat_full(SYSTEM, user, answer_schema, ANSWER_TOKENS, 0.4, False)
        return text, stats, time.monotonic()

    def _first_delay(self, name: str) -> float:
        """Spread the first questions over a few seconds so a full roster doesn't arrive at once."""
        spread = min(self.every, 10.0)
        names = self.character_names
        if name in names and len(names) > 1:
            return spread * names.index(name) / len(names)
        return spread * int.from_bytes(hashlib.sha256(name.encode()).digest()[:4], "big") / 0xFFFFFFFF

    @staticmethod
    def _signature(ch) -> tuple:
        """Changes that are worth a fresh decision."""
        conn, me = ch.conn, ch.conn.me()
        invites = tuple(sorted((conn.invite_from(i) or "").casefold() for i in conn.invites()))
        bag_free = me.bag_free() if getattr(me, "bag_known", False) else None
        return (str(conn.map_name), int(me.level), tuple(sorted(n.casefold() for n in conn.party_roster())),
                invites, bag_free is not None and bag_free <= 3)

    def _trigger(self, ch, now: float) -> str:
        name = ch.name
        if name not in self.next_at:
            self.next_at[name] = now + self._first_delay(name)
            return ""
        if now - self.last_ask.get(name, -1e9) < self.min_gap or now < self.retry_at.get(name, 0.0):
            return ""
        if ch.mind.ai_choice is None:
            return ch.mind.ai_dropped or "choose"
        if self._signature(ch) != self.signature.get(name):
            return "something changed"
        if now >= self.next_at[name]:
            return "rethink"
        return ""

    @staticmethod
    def _invites(ch) -> list[tuple]:
        out = []
        for invite_id in ch.conn.invites():
            who = ch.conn.invite_from(invite_id) or ""
            if not who:
                continue
            info = ch.society.member_info(who) if getattr(ch, "society", None) is not None else None
            out.append((who, info.get("level") if info else None, info.get("job") if info else None))
        return out

    def _intent(self, ch, box, now: float, verb: str, args: dict, why: str, minutes: float) -> bool:
        n = self.seq[ch.name] = self.seq.get(ch.name, 0) + 1
        ok, problem, intent = box.validate({"seq": -n, "verb": verb, "args": args, "reason": why,
                                            "source": "character_ai", "minutes": minutes}, now)
        if not ok:
            self.log(f"{ch.name}: AI {verb} not used ({problem})")
            return False
        if verb in ("prefer_spot", "seek_party", "leave_party"):
            # Only the AI's latest pick of its own counts; owner and mailbox intents stay.
            ch.mind.intents = [i for i in ch.mind.intents if i.source != "character_ai"]
        return box.apply(intent, now)

    def _apply(self, ch, box, now: float, ask: _Ask, option: Option, why: str, say: str, stats: dict,
               waited: float) -> None:
        name = ch.name
        sit = ch.situation(now)
        invites = self._invites(ch)
        fresh = {o.key for o in build_menu(ch.mind, sit, invites)}
        if option.key not in fresh:
            self._fallback(ch, now, "stale", f"{option.kind} {option.spot or option.who or ''} is no longer possible")
            return
        kind = option.kind
        if kind in AI_CHOICE_ACTIVITIES:
            ch.mind.set_ai_choice(kind, why, now + HOLD[kind], option.spot)
            if kind == "hunt":
                # Party votes and the state files see the pick too.
                self._intent(ch, box, now, "prefer_spot", {"spot": option.spot}, why, HOLD["hunt"] / 60)
        elif kind == "seek_party":
            self._intent(ch, box, now, "seek_party", {}, why, 10)
        elif kind == "leave_party":
            self._intent(ch, box, now, "leave_party", {}, why, 2)
        elif kind == "accept_invite":
            self._intent(ch, box, now, "accept_invite", {"name": option.who}, why, 1)
        if kind not in AI_CHOICE_ACTIVITIES and ch.mind.ai_choice is None:
            # A party pick says nothing about what to do meanwhile: carry on with the current
            # activity until the next decision point, rather than asking again in seconds.
            cur = ch.mind.current
            if cur is not None and cur.activity in AI_CHOICE_ACTIVITIES:
                ch.mind.set_ai_choice(cur.activity, why, now + self.every, cur.spot)
        # An invite the AI saw and didn't take is turned down, as a player would let it go.
        offered = {o.who.casefold() for o in ask.menu if o.kind == "accept_invite" and o.who}
        taken = option.who.casefold() if kind == "accept_invite" and option.who else None
        for invite_id in list(ch.conn.invites()):
            who = (ch.conn.invite_from(invite_id) or "").casefold()
            if who in offered and who != taken:
                ch.conn.refuse_invite(invite_id)
        if say:
            self._intent(ch, box, now, "say", {"text": say}, why, 1)
        ch.next_think = now
        self.counts["picks"] += 1
        self.last_success_by_character[name] = now
        self.last_success_at = now
        self.last_error = ""
        latency = round(1000 * waited)
        if self.events is not None:
            self.events.log(name, "ai_pick", option=kind, spot=option.spot, who=option.who, why=why,
                            said=bool(say), trigger=ask.trigger, latency_ms=latency, menu=len(ask.menu),
                            **{k: stats.get(k) for k in ("prompt_tokens", "answer_tokens", "prompt_ms",
                                                         "answer_ms", "load_ms") if isinstance(stats, dict)})
        self.log(f"{name}: AI picks {option.label} ({why})")
        self._status(ch, pending=False, last_result="applied", last_pick=f"{kind} {option.spot or option.who or ''}".strip(),
                     why=why, latency_ms=latency)

    def _fallback(self, ch, now: float, kind: str, detail: str) -> None:
        """The AI missed this decision: the mind's own choice stands (it already runs)."""
        name = ch.name
        self.counts[kind] += 1
        self.retry_at[name] = now + RETRY_AFTER if kind in ("late", "error") else now
        if now - self.last_fallback_log.get(name, -1e9) >= FALLBACK_LOG_EVERY:
            self.last_fallback_log[name] = now
            if self.events is not None:
                self.events.log(name, "ai_fallback", why=kind, detail=detail[:200])
            self.log(f"{name}: AI {kind} ({detail}); playing on its own choice")
        if ch.conn.invites():
            ch._handle_invites(now)                  # an invite never waits on a missing AI
        self._status(ch, pending=False, last_result=kind, error=detail[:200])

    def _status(self, ch, **fields) -> None:
        ch.character_ai_status = {
            **getattr(ch, "character_ai_status", {}), "enabled": True, "provider": "ollama",
            "mode": "plays", "model": getattr(self.ai, "model", "?"), "interval_seconds": self.every,
            "answer_within_seconds": self.answer_within, "picks": self.counts["picks"],
            "misses": self.counts["late"] + self.counts["error"] + self.counts["stale"],
            "updated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"), **fields}
