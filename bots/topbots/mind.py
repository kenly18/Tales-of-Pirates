"""One mind per bot: what this character wants to do now, and why.

This is the "Mind" layer of AGENCY-PLAN.md. It has no connection and sends nothing:
the body (live_character.py) describes the moment in a `Situation`, the mind answers
with a `Decision` that carries a plain-language reason, and the body carries it out.
Keeping it pure means the simulator can run the same mind (ENHANCEMENTS K1), and every
choice can be tested and logged.

Each bot is different because of its `Profile` (Nick Yee's three motivations plus play
style, seeded from its name and saved), its `Memory` (spots, people, places; saved
between sessions) and its goals (from rules, and from the manager AI as validated
intents). Choices are utility scores with inertia and a little noise: people stick with
what they're doing for a while, and they aren't optimal.
"""
from __future__ import annotations

import json
import math
import random
import time
from dataclasses import asdict, dataclass, field
from pathlib import Path

ACTIVITIES = ("hunt", "rest", "retreat", "town", "explore", "socialize")
AI_PLAN_SOURCES = {"character_ai", "ollama", "llama", "chatgpt", "claude", "codex", "external_ai"}
# The owner's orders (Control Room / `manage.py tell --by Owner|Kenly`) outrank the AI and this
# mind; only survival (step 1 of decide) and the server's own limits come first. Before this,
# an owner prefer_spot added +2 against the AI's +8 and was often ignored (review of PR #28).
OWNER_SOURCES = {"owner", "kenly"}
OWNER_WEIGHT = 100.0


FORSAKEN_CITY_MAPS = frozenset({"abandonedcity", "abandonedcity2", "abandonedcity3"})
LATER_PHASE_MAPS = frozenset({"darkswamp", "puzzleworld", "puzzleworld2", "garner2"})


def xp_divisor(player_level: int, monster_level: int) -> float:
    """How much the server divides a kill's XP by for this level gap (exp_and_level.lua)."""
    gap = int(player_level) - int(monster_level)
    if gap >= 4:
        return min(10.0, 1 + abs(gap - 4) * 0.4)
    if gap <= -10:
        return min(4.0, 1 + abs(gap - 10) * 0.1)
    return 1.0


def is_owner(source: str) -> bool:
    return str(source or "").casefold() in OWNER_SOURCES


# ---------------------------------------------------------------- who the bot is

# SP matters only when nearly empty, and a rested character needs only some of it: a basic attack
# costs none. Live run 2026-12-05: 10 of 20 characters stood in town at 100% HP for 5+ minutes
# "resting until 88% (now 55%)" on SP, which regenerates far more slowly than HP.
SP_REST_BELOW = 15.0
SP_RESTED_AT = 40.0
REST_GIVE_UP = 180.0     # seconds: still resting with HP fine after this, get up and play

@dataclass
class Profile:
    """Stable per bot. Motivations follow Yee's three nearly independent drives; style
    values change how those drives play out. All 0..1."""
    name: str
    achievement: float = 0.5   # levels, gear, efficiency, finishing goals
    social: float = 0.5        # parties, chatting, helping, friends
    immersion: float = 0.5     # exploring, sightseeing, wandering, curiosity
    caution: float = 0.5       # rests earlier, retreats earlier, avoids risky spots
    aggression: float = 0.5    # hunts above its level, fights longer
    chattiness: float = 0.5    # how often it says something
    patience: float = 0.5      # how long it stays at one spot or in one party

    @classmethod
    def for_name(cls, name: str) -> "Profile":
        rng = random.Random(f"profile:{name}")

        def trait(mean: float = 0.5, spread: float = 0.22) -> float:
            return round(min(1.0, max(0.0, rng.gauss(mean, spread))), 2)

        return cls(name=name, achievement=trait(), social=trait(), immersion=trait(),
                   caution=trait(), aggression=trait(0.45), chattiness=trait(0.45), patience=trait())

    # Derived thresholds, in one place so behaviour and logs agree.
    @property
    def retreat_hp(self) -> float:      # below this, get out of the fight
        return 22 + 18 * self.caution

    @property
    def rest_below(self) -> float:      # out of a fight, sit down below this HP/SP
        return 40 + 25 * self.caution

    @property
    def rested_at(self) -> float:       # get up again at this
        return 80 + 15 * self.caution


    @property
    def spot_patience(self) -> float:   # seconds a quiet or dull spot is tolerated
        return 45 + 150 * self.patience + 60 * self.achievement

    @property
    def party_minutes(self) -> float:   # how long a party usually lasts for this bot
        return 30 + 90 * (0.5 * self.social + 0.5 * self.patience)

    def summary(self) -> str:
        traits = {"achiever": self.achievement, "socializer": self.social, "explorer": self.immersion}
        top = max(traits, key=traits.get)
        mood = "careful" if self.caution > 0.6 else "bold" if self.aggression > 0.6 else "easygoing"
        return f"{mood} {top}"


# ---------------------------------------------------------------- what the bot remembers
@dataclass
class SpotMemory:
    visits: int = 0
    seconds: float = 0.0
    kills: int = 0
    xp: float = 0.0
    deaths: list = field(default_factory=list)   # wall-clock times
    last_visit: float = 0.0

    def xp_per_min(self) -> float:
        return 60.0 * self.xp / self.seconds if self.seconds > 30 else 0.0


@dataclass
class PersonMemory:
    seconds_together: float = 0.0
    parties: int = 0
    last_seen: float = 0.0
    left_me: int = 0        # times they left a party we were in

    def liking(self) -> float:
        """-1..1: time together builds it, being abandoned costs it."""
        return max(-1.0, min(1.0, math.tanh(self.seconds_together / 7200) - 0.15 * self.left_me))


class Memory:
    """What a bot has lived through. Small, bounded, saved as JSON per bot."""

    MAX_EVENTS = 200

    def __init__(self):
        self.spots: dict[str, SpotMemory] = {}
        self.people: dict[str, PersonMemory] = {}
        self.maps_seen: set[str] = set()
        self.events: list[dict] = []   # {t, kind, text, importance}

    def spot(self, key: str) -> SpotMemory:
        return self.spots.setdefault(key, SpotMemory())

    def person(self, name: str) -> PersonMemory:
        return self.people.setdefault(name.casefold(), PersonMemory())

    def note(self, kind: str, text: str, importance: int = 1, t: float | None = None) -> None:
        self.events.append({"t": round(t if t is not None else time.time()), "kind": kind,
                            "text": text[:160], "importance": importance})
        if len(self.events) > self.MAX_EVENTS:
            # Forget the least important old things first, as people do.
            self.events.sort(key=lambda e: (e["importance"], e["t"]))
            self.events = sorted(self.events[len(self.events) - self.MAX_EVENTS:], key=lambda e: e["t"])

    def recent_deaths(self, key: str, now_wall: float, window: float = 3600) -> int:
        s = self.spots.get(key)
        return sum(1 for t in s.deaths if now_wall - t <= window) if s else 0

    def to_dict(self) -> dict:
        return {"spots": {k: asdict(v) for k, v in self.spots.items()},
                "people": {k: asdict(v) for k, v in self.people.items()},
                "maps_seen": sorted(self.maps_seen), "events": self.events}

    @classmethod
    def from_dict(cls, data: dict) -> "Memory":
        m = cls()
        for k, v in (data.get("spots") or {}).items():
            m.spots[k] = SpotMemory(**{f: v[f] for f in SpotMemory.__dataclass_fields__ if f in v})
        for k, v in (data.get("people") or {}).items():
            m.people[k] = PersonMemory(**{f: v[f] for f in PersonMemory.__dataclass_fields__ if f in v})
        m.maps_seen = set(data.get("maps_seen") or ())
        m.events = list(data.get("events") or ())[-cls.MAX_EVENTS:]
        return m


def load_self(name: str, data_dir: Path | None) -> tuple[Profile, Memory]:
    """The bot's saved profile and memory, or a fresh profile seeded from its name."""
    if data_dir is not None:
        path = Path(data_dir) / f"{name}.mind.json"
        if path.exists():
            try:
                data = json.loads(path.read_text(encoding="utf-8"))
                prof = data.get("profile") or {}
                profile = Profile(**{f: prof[f] for f in Profile.__dataclass_fields__ if f in prof})
                profile.name = name
                return profile, Memory.from_dict(data.get("memory") or {})
            except (OSError, ValueError, TypeError):
                pass   # a damaged file shouldn't stop the bot; start fresh
    return Profile.for_name(name), Memory()


def save_self(profile: Profile, memory: Memory, data_dir: Path | None) -> None:
    if data_dir is None:
        return
    path = Path(data_dir) / f"{profile.name}.mind.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps({"profile": asdict(profile), "memory": memory.to_dict()}, indent=1),
                   encoding="utf-8")
    tmp.replace(path)


# ---------------------------------------------------------------- the moment
@dataclass
class SpotView:
    key: str
    monster: str
    level: int
    x: float
    y: float
    distance: float = 0.0
    others_there: int = 0          # players not in my party near it
    spawns: int = 1                # monsters that live there (the server's spawn regions)


@dataclass
class Mate:
    name: str
    level: int
    hp_pct: float
    distance: float
    activity: str = ""


@dataclass
class Situation:
    now: float                     # monotonic seconds
    wall: float                    # time.time(), for memory
    name: str
    level: int
    job: str
    map_name: str
    hp_pct: float
    sp_pct: float
    potions: int
    bag_free: int | None           # None when the bag isn't known
    gold: int = 0
    threats: int = 0               # monsters attacking me or a party mate I can see
    fighting: bool = False
    party: list = field(default_factory=list)       # Mates (not including me)
    party_spot: str | None = None                   # the party plan's spot key, if any
    party_minutes: float = 0.0                      # how long I've been in this party
    spots: list = field(default_factory=list)       # SpotViews on this map
    current_spot: str | None = None
    spot_seconds: float = 0.0                       # time at the current spot
    spot_quiet_seconds: float = 0.0                 # time with nothing to hunt nearby
    session_minutes: float = 0.0
    minutes_alone: float = 0.0                      # since I was last in a party
    in_town: bool = False
    hp_floor: float = 0.0                           # the body's current floor (see retreat_line)
    level_phase: int = 45


@dataclass
class Intent:
    """A validated suggestion from the manager AI, the owner or ChatGPT."""
    seq: int
    verb: str
    args: dict
    reason: str
    source: str
    expires: float                 # monotonic


RETREAT_MARGIN = 25.0     # keep running from a chaser only while HP is under the line + this
RETREAT_MAX = 30.0        # seconds of running before turning to fight a chaser that keeps up


@dataclass
class Decision:
    activity: str
    reason: str
    spot: str | None = None        # spot key for hunt/explore
    point: tuple | None = None
    wants_party: bool = False
    leave_party: bool = False
    leave_reason: str = ""
    scores: dict = field(default_factory=dict)

    def summary(self) -> str:
        where = f" {self.spot}" if self.spot else ""
        return f"{self.activity}{where}: {self.reason}"


# ---------------------------------------------------------------- deciding
class Mind:
    def __init__(self, profile: Profile, memory: Memory | None = None, rng: random.Random | None = None):
        self.p = profile
        self.memory = memory or Memory()
        self.rng = rng or random.Random()
        self.intents: list[Intent] = []
        self.current: Decision | None = None
        self.since: float = 0.0             # when the current activity started
        self._taste = random.Random(f"taste:{profile.name}")
        self._spot_taste: dict[str, float] = {}
        # Spots where I stood around with nothing free to hit (others had it all):
        # key -> until when I'd rather not go back. Not saved; crowds move on.
        self.crowded: dict[str, float] = {}
        self.unreachable: dict[str, float] = {}     # spots I couldn't walk to, until when
        # Owner 2026-12-10: set parties with a leader. A character in one never looks for another
        # group and never leaves its own (live_character keeps the party together).
        self.fixed_party = False
        self.bored: dict[str, float] = {}           # spots I've had enough of for now

    # ---- intents (already validated by manager.IntentBox) ----
    def add_intent(self, intent: Intent) -> None:
        self.intents = [i for i in self.intents if i.seq != intent.seq] + [intent]

    def active_intents(self, now: float, verb: str | None = None) -> list[Intent]:
        self.intents = [i for i in self.intents if i.expires > now]
        return [i for i in self.intents if verb is None or i.verb == verb]

    def goals(self, now: float) -> list[dict]:
        return [dict(i.args, source=i.source) for i in self.active_intents(now, "set_goal")]

    # ---- spots ----
    @staticmethod
    def spot_kind(key: str) -> str:
        """The kind of ground a spot key names: "garner:littlesquirt:2" -> "garner:littlesquirt"."""
        parts = str(key).split(":")
        return ":".join(parts[:2]) if len(parts) >= 3 else str(key)

    def taste(self, key: str) -> float:
        """A stable personal liking for a spot (people have favourites for no reason)."""
        if key not in self._spot_taste:
            self._spot_taste[key] = self._taste.uniform(-0.35, 0.35)
        return self._spot_taste[key]

    def safe_level(self, sit: Situation) -> int:
        """Spots are judged by the weakest member present, not by me alone."""
        levels = [sit.level] + [m.level for m in sit.party]
        return min(levels)

    @staticmethod
    def _map_id(sit: Situation, spot: SpotView) -> str:
        parts = spot.key.split(":", 1)
        return (parts[0] if len(parts) == 2 else sit.map_name).casefold()

    @staticmethod
    def _is_forsaken_city_map(map_id: str) -> bool:
        return map_id.casefold() in FORSAKEN_CITY_MAPS

    @classmethod
    def _is_forsaken_city(cls, spot: SpotView, sit: Situation) -> bool:
        return cls._is_forsaken_city_map(cls._map_id(sit, spot))

    @staticmethod
    def _forsaken_city_entry_eligible(sit: Situation) -> bool:
        # Owner decision 2026-12-04: bots enter only at the phase level (45), every member;
        # the server's 30-45 range is for players.
        return all(sit.level_phase <= level <= sit.level_phase
                   for level in [sit.level, *(mate.level for mate in sit.party)])

    def _safe_forsaken_city_spot(self, spot: SpotView, sit: Situation) -> bool:
        if (not self._is_forsaken_city(spot, sit) or not self._forsaken_city_entry_eligible(sit)
                or spot.level > sit.level_phase or (self.p.caution > 0.3 and not sit.party)):
            return False
        ref = self.safe_level(sit)
        group = 2.0 if len(sit.party) >= 2 else 1.0 if sit.party else 0.0
        weak = 1.5 if (sit.job or "").casefold() in ("newbie", "") else 0.0
        danger = max(1.0, 0.5 + 2 * self.p.aggression - 1.5 * self.p.caution + group - weak)
        return spot.level <= ref + danger

    def _score_context(self, sit: Situation) -> dict:
        """What score_spot needs that is the same for every spot of one situation.

        A party vote scores every spot on the map for every member each time the party plan
        is reviewed (~750 spots x 50 characters); working these out once per situation instead
        of once per spot was most of the runner's time (2026-12-10 profile: 624 ms a round).
        """
        signature = (tuple(i.seq for i in self.intents), len(self.memory.spots))
        ctx = sit.__dict__.get("_score_context")
        if ctx is not None and ctx["signature"] == signature:
            return ctx
        p = self.p
        size = 1 + len(sit.party)
        group = 2.0 if size >= 3 else 1.0 if size == 2 else 0.0
        weak = 1.5 if (sit.job or "").casefold() in ("newbie", "") else 0.0
        floor = 2.0 if sit.level < 10 else 1.0
        avoid: dict[str, bool] = {}
        for i in self.active_intents(sit.now, "avoid_spot"):
            key = i.args.get("spot")
            avoid.setdefault(key, [])
            avoid[key].append(is_owner(i.source))
        prefer: dict[str, list] = {}
        for i in self.active_intents(sit.now, "prefer_spot"):
            prefer.setdefault(i.args.get("spot"), []).append(i.source)
        ctx = {
            "signature": signature,
            "ref": self.safe_level(sit),
            "group": group,
            "weak": weak,
            "aim": -1.5 + 2.5 * p.aggression - 1.5 * p.caution + group - weak,
            "danger": max(floor, 0.5 + 2 * p.aggression - 1.5 * p.caution + group - weak),
            "best_xp": max((m.xp_per_min() for m in self.memory.spots.values()), default=0) or 1,
            "level_goals": sum(1 for g in self.goals(sit.now) if g.get("kind") == "level"),
            "avoid": avoid,
            "prefer": prefer,
            "forsaken_eligible": self._forsaken_city_entry_eligible(sit),
        }
        sit.__dict__["_score_context"] = ctx
        return ctx

    def score_spot(self, spot: SpotView, sit: Situation) -> tuple[float, str]:
        p, mem = self.p, self.memory.spots.get(spot.key)
        ctx = self._score_context(sit)
        ref = ctx["ref"]
        map_id = self._map_id(sit, spot)
        forsaken_city = map_id in FORSAKEN_CITY_MAPS
        later_phase = map_id in LATER_PHASE_MAPS
        if spot.level > sit.level_phase:
            return -1e9, f"above the level-{sit.level_phase} phase"
        if later_phase:
            return -1e9, "later-phase ground is closed in this level phase"
        if forsaken_city and not ctx["forsaken_eligible"]:
            return -1e9, f"Forsaken City entry requires every party member to be level {sit.level_phase}"
        # Solo players hunt at or a little below their level; groups and bold players go
        # higher. Live pilot 2026-11-30: five level-12 Newbies nearly died to level-13
        # Oysters, so a monster above the weakest member's level is a real risk.
        # Newbies have no class skills yet: they are weaker than their level says.
        aim = ctx["aim"]
        diff = spot.level - ref
        score = 1.0 - abs(diff - aim) / 6.0
        bits = [f"lv{spot.level} {spot.monster}"]
        # Never "too strong" at or one above my own level (a lv3 shied from lv3 Squirts); under
        # level 10, two above (live run 2026-12-09: level-1s walked 500+ tiles past the level-3
        # Squirts every new player starts on, for level-1 Shrubs).
        danger = ctx["danger"]
        if forsaken_city and not self._safe_forsaken_city_spot(spot, sit):
            return -1e9, "no sustainable Forsaken City ground is safe for this party"
        if sit.level >= sit.level_phase and not forsaken_city:
            return -1e9, "level goal reached; waiting for the Forsaken City route"
        if diff > danger:
            score -= 3.0
            bits.append("too strong")
        elif diff < -8:
            score -= 0.6
            bits.append("too easy")
        # The server's own XP rule (exp_and_level.lua): 4+ levels above the monster, each
        # member's XP is divided by 1 + 0.4 per level beyond 3 (at most 10x). Live run
        # 2026-12-09: level 16-19 characters farmed level-9 Clams for under half the XP.
        divisor = xp_divisor(sit.level, spot.level)
        if divisor > 1.0:
            score -= 1.5 * (1 - 1 / divisor) * (0.5 + p.achievement)
            bits.append(f"XP /{divisor:.1f}")
        if mem and mem.seconds > 60:
            score += 0.5 * p.achievement * mem.xp_per_min() / ctx["best_xp"]
        deaths = self.memory.recent_deaths(spot.key, sit.wall)
        if deaths:
            score -= 0.7 * deaths * (0.5 + p.caution)
            bits.append(f"died here {deaths}x")
        if not mem or mem.visits == 0:
            score += 0.6 * p.immersion
            bits.append("new to me")
        if spot.spawns > 1:
            # Players go where monsters are thick: a field of 8 beats a lone spawn point.
            score += 0.1 * min(5.0, spot.spawns - 1) * (0.5 + p.achievement)
            bits.append(f"{spot.spawns} monsters")
        # Walking is time not spent hunting: a spot across the map has to be much better.
        # (The old cap of 0.4 let a +-0.35 taste send a bot 145,000 units away.)
        # Live run 2026-12-05: parties still crossed 51,000 units for a spot that was barely
        # better, and some died on the way. About 0.5 per 10,000 units now, capped at 4.
        score -= min(4.0, spot.distance / 10000 * (0.6 - 0.2 * p.immersion))
        if spot.others_there:
            # A field of 8 monsters holds more hunters than a single spawn point does.
            score -= 0.3 * spot.others_there * (1.3 - p.social) / max(1.0, spot.spawns / 4)
            bits.append(f"{spot.others_there} others")
        if self.unreachable.get(spot.key, 0.0) > sit.now:
            score -= 2.5
            bits.append("can't find a way there")
        if self.bored.get(spot.key, 0.0) > sit.now:
            score -= 0.4 + 0.6 * (1 - p.achievement)
            bits.append("had enough of it for now")
        if self.crowded.get(spot.key, 0.0) > sit.now:
            score -= 1.2
            bits.append("nothing free there last time")
        for owner_said in ctx["avoid"].get(spot.key, ()):
            if owner_said:
                source = next(i.source for i in self.active_intents(sit.now, "avoid_spot")
                              if i.args.get("spot") == spot.key and is_owner(i.source))
                return -1e9, f"{source} said to stay away from it"
            score -= 3.0
        for source in ctx["prefer"].get(spot.key, ()):
            # The owner's order wins; the character AI's plan leads over this mind's
            # background scoring; immediate retreat and server safety still take priority.
            if is_owner(source):
                score += OWNER_WEIGHT
                bits.append(f"{source}'s order")
            else:
                score += 8.0 if source.casefold() in AI_PLAN_SOURCES else 2.0
                bits.append(f"{source} suggests it")
        if ctx["level_goals"] and 0 <= diff <= danger:
            score += 0.3 * ctx["level_goals"]   # a level goal favours spots that give real xp
        if sit.level < sit.level_phase and 0 <= diff <= danger:
            score += 0.35
            bits.append(f"working toward level {sit.level_phase}")
        if forsaken_city and sit.level >= 30:
            score += 1.5 if sit.level < sit.level_phase else 5.0
            bits.append("Forsaken City progression ground")
            if sit.level >= sit.level_phase:
                bits.append("level goal reached; sustainable capstone farm")
        score += self.taste(spot.key)
        return score, ", ".join(bits)

    def best_spot(self, sit: Situation, exclude: str | None = None) -> tuple[SpotView | None, float, str]:
        best, best_s, why = None, -1e9, ""
        for spot in sit.spots:
            if spot.key == exclude:
                continue
            s, w = self.score_spot(spot, sit)
            if s <= -1e9:
                continue
            if s > best_s:
                best, best_s, why = spot, s, w
        return best, best_s, why

    def owner_spot(self, sit: Situation) -> tuple[SpotView | None, str]:
        """The ground the owner ordered, if it is allowed: (spot, "") or (None, why it was refused).

        Server and phase limits always refuse it. In a party the order also has to be safe for
        the weakest member, since the whole party follows it (review of PR #29).
        """
        for i in reversed(self.active_intents(sit.now, "prefer_spot")):
            if not is_owner(i.source):
                continue
            spot = next((s for s in sit.spots if s.key == i.args.get("spot")), None)
            if spot is None:
                return None, f"{i.source}'s order: {i.args.get('spot')} is not on this map"
            score, why = self.score_spot(spot, sit)
            if score <= -1e9:
                return None, f"{i.source}'s order refused: {why}"
            if sit.party and "too strong" in why:
                weakest = min(sit.party, key=lambda m: m.level)
                return None, (f"{i.source}'s order refused: lv{spot.level} {spot.monster} is too strong "
                              f"for {weakest.name} (lv{weakest.level})")
            return spot, ""
        return None, ""

    def vote(self, sit: Situation) -> dict[str, float]:
        """This member's opinion of every spot, for the party's shared plan."""
        return {spot.key: self.score_spot(spot, sit)[0] for spot in sit.spots}

    # ---- the choice ----
    def retreat_line(self, sit: Situation) -> float:
        """The body passes its own floor (which rises for a while after a death)."""
        return max(self.p.retreat_hp, getattr(sit, "hp_floor", 0.0) or 0.0)

    def decide(self, sit: Situation) -> Decision:
        p = self.p
        cur = self.current.activity if self.current else None
        low = self.recovery_low(sit)

        # 1. Survival overrides everything (and can't be vetoed by an intent).
        if sit.hp_pct < self.retreat_line(sit) and (sit.threats or sit.fighting) and self.should_flee(sit):
            return self._set(sit, Decision("retreat", f"HP {sit.hp_pct:.0f}% under {self.retreat_line(sit):.0f}%, getting out"))
        if (sit.level >= sit.level_phase and not self._is_forsaken_city_map(sit.map_name)
                and (sit.threats or sit.fighting)):
            return self._set(sit, Decision("retreat", "level cap reached; disengaging to preserve Forsaken City eligibility"))
        if self.active_intents(sit.now, "retreat"):
            i = self.active_intents(sit.now, "retreat")[0]
            self.intents.remove(i)
            return self._set(sit, Decision("retreat", f"{i.source}: {i.reason}"))
        if (cur == "retreat" and sit.threats and sit.hp_pct < self.retreat_line(sit) + RETREAT_MARGIN
                and sit.now - self.since < RETREAT_MAX):
            # Only while still hurt, and not for ever (live run 2026-12-10: Bot7Arrow "retreated"
            # at full HP for 37 minutes from a monster it could not outrun). Then turn and fight.
            return self._keep(sit, "still being chased")

        scores: dict[str, float] = {}
        reasons: dict[str, str] = {}

        # 2. Recovering.
        if not sit.threats:
            rested_long = cur == "rest" and sit.now - self.since >= REST_GIVE_UP and sit.hp_pct >= p.rest_below
            if rested_long:
                # SP is not coming back fast enough; play on HP for a while (basic attacks cost none).
                self.sp_rest_off_until = sit.now + 300.0
                low = self.recovery_low(sit)
            if cur == "rest" and not self.rested(sit) and not rested_long:
                scores["rest"], reasons["rest"] = 2.0, f"resting until {p.rested_at:.0f}% (now {low:.0f}%)"
            elif low < p.rest_below:
                scores["rest"] = 1.0 + (p.rest_below - low) / 40
                reasons["rest"] = f"HP/SP {low:.0f}%, sitting down"
            if cur == "retreat":
                scores["rest"] = max(scores.get("rest", 0), 1.5)
                reasons.setdefault("rest", "got away; catching my breath")

        # 3. Errands.
        town = 0.0
        why_town = []
        if sit.bag_free is not None and sit.bag_free <= 1:
            town += 1.2
            why_town.append("bag full")
        if sit.potions == 0 and sit.level >= 5:
            town += 0.4 + 0.6 * p.caution
            why_town.append("out of potions")
        for i in self.active_intents(sit.now, "go_to_town"):
            if is_owner(i.source) and cur == "town" and sit.in_town and sit.now - self.since >= 90:
                self.intents = [x for x in self.intents if x is not i]   # done: it went to town
                continue
            town += OWNER_WEIGHT if is_owner(i.source) else 5.0 if i.source.casefold() in AI_PLAN_SOURCES else 1.5
            why_town.append(f"{i.source}: {i.reason}")
        if cur == "town" and sit.in_town and sit.now - self.since < 90:
            town = max(town, 1.0)
            why_town = why_town or ["sorting things out in town"]
        if town:
            scores["town"], reasons["town"] = town, ", ".join(why_town)

        # 4. Hunting: where would I like to be? (in a party, the party plan decides)
        owner_target, owner_refused = self.owner_spot(sit) if sit.party else (None, "")
        if owner_target is not None:
            # The owner's order leads the party too (the party plan follows it on its next pass).
            hunt_spot, hunt_score, hunt_why = owner_target, 1.0, self.score_spot(owner_target, sit)[1]
        elif sit.party and sit.party_spot:
            target = next((s for s in sit.spots if s.key == sit.party_spot), None)
            target_score, target_why = self.score_spot(target, sit) if target is not None else (-1e9, "")
            if target is not None and target_score > -1e9:
                hunt_spot, hunt_score, hunt_why = target, 1.0, "with my party"
            else:
                hunt_spot, hunt_score, hunt_why = self.best_spot(sit)
            if owner_refused:
                hunt_why = f"{hunt_why}; {owner_refused}"
        else:
            heading = self.current.spot if cur == "hunt" and self.current else None
            # The spot I set out for wins over one I'm only passing through (live run:
            # BotArrow walked past Squirts on the way to Snails and kept flipping).
            committed = heading or sit.current_spot
            arrived = committed is not None and committed == sit.current_spot
            # Standing at a spot where every monster is someone else's: give it up for a
            # while. (Live run 2026-11-30: Bot3Cleric waited 4 minutes at a Snail spot
            # shared with nine other bots, because it was still her favourite.)
            if arrived and sit.spot_quiet_seconds > min(45.0, p.spot_patience * 0.4):
                self.crowded[committed] = sit.now + 240 + 300 * p.patience
            # Even a good spot gets old; players move around (owner, live run: "BotScout
            # still camping the same spot"). Achievers stay longer and come back sooner.
            if arrived and sit.spot_seconds > 2.5 * p.spot_patience:
                self.bored[committed] = sit.now + 300 + 300 * (1 - p.achievement)
            hunt_spot, hunt_score, hunt_why = self.best_spot(sit)
            # Stick with the spot I'm at, or the one I'm already walking to. Live run
            # 2026-11-30: with inertia only on arrival, a bot on its way re-picked among
            # equal Snail spots every few seconds and never got anywhere.
            here = next((s for s in sit.spots if s.key == committed), None)
            if here is not None and here is not hunt_spot:
                here_score, here_why = self.score_spot(here, sit)
                if here_score > -1e9:
                    tired = max(self.bored.get(committed, 0.0), self.crowded.get(committed, 0.0)) > sit.now
                    stay = here_score + (0.0 if tired else 0.35)           # inertia
                    if stay >= hunt_score:
                        hunt_spot, hunt_score, hunt_why = here, stay, here_why
        if hunt_spot is not None:
            scores["hunt"] = 0.6 + 0.5 * p.achievement + 0.2 * max(-1, min(1, hunt_score))
            reasons["hunt"] = hunt_why
            # "Hunt here" from the owner is an order to hunt, not only a choice of ground.
            if any(is_owner(i.source) and i.args.get("spot") == hunt_spot.key
                   for i in self.active_intents(sit.now, "prefer_spot")):
                scores["hunt"] += OWNER_WEIGHT

        # 5. Exploring: curiosity about a kind of monster I have never hunted.
        # Live run 2026-12-09: every one of the 44 Little Squirt spots counted as a new place
        # and the farthest was picked, so three level-1 explorers walked from spot to spot for
        # two hours without a kill, crossed level-15 Crab ground and died 7-8 times each.
        # Now a kind of monster is new once, the nearest one is visited, and never one that
        # is too strong for me.
        explore_spot = None
        if not sit.party:
            seen = {self.spot_kind(k) for k in self.memory.spots}
            for s in sorted((s for s in sit.spots if self.spot_kind(s.key) not in seen),
                            key=lambda s: s.distance):
                explore_score, explore_why = self.score_spot(s, sit)
                if explore_score > -1e9 and "too strong" not in explore_why:
                    explore_spot = s                  # the nearest new kind I can handle
                    break
        if explore_spot is not None:
            boredom = min(1.0, sit.spot_seconds / (4 * p.spot_patience))
            scores["explore"] = 0.15 + 0.55 * p.immersion + 0.3 * boredom
            reasons["explore"] = f"never hunted {explore_spot.monster}s here; going to have a look"

        # 6. Socializing: hang around town after a long session.
        if sit.session_minutes > 60 and not sit.party:
            scores["socialize"] = 0.1 + 0.6 * p.social * min(1.0, sit.session_minutes / 180)
            reasons["socialize"] = "long session; taking it easy in town"

        # Inertia for the current activity, noise for everyone.
        if cur in scores:
            scores[cur] += 0.25
        for k in scores:
            scores[k] += self.rng.uniform(0, 0.12)
        if not scores:
            reason = ("no safe Forsaken City ground or source-backed route is available; "
                      "waiting for a safe party/travel option"
                      if sit.level >= sit.level_phase else "nothing to do here")
            return self._set(sit, Decision("rest", reason))
        choice = max(scores, key=scores.get)
        spot = hunt_spot if choice == "hunt" else explore_spot if choice == "explore" else None
        d = Decision(choice, reasons[choice], spot=spot.key if spot else None,
                     point=(spot.x, spot.y) if spot else None, scores={k: round(v, 2) for k, v in scores.items()})
        d.wants_party, why_party = self.wants_party(sit)
        leave, why_leave = self.wants_to_leave(sit)
        d.leave_party, d.leave_reason = leave, why_leave
        if choice == cur and self.current and self.current.spot == d.spot:
            self.current = d                 # same thing; keep the start time
            return d
        return self._set(sit, d)

    def wants_party(self, sit: Situation) -> tuple[bool, str]:
        if sit.party or sit.level < 3 or self.fixed_party:
            return False, ""
        for i in self.active_intents(sit.now, "seek_party"):
            return True, f"{i.source}: {i.reason}"
        if sit.level >= 30 and self.p.caution > 0.3:
            return True, "Forsaken City is safer with a party"
        lonely = min(1.0, sit.minutes_alone / (2 + 12 * (1 - self.p.social)))
        drive = 0.3 + 0.4 * self.p.social + 0.3 * self.p.achievement
        if drive * lonely > 0.45:
            return True, f"been alone {sit.minutes_alone:.0f} min"
        if sit.spot_quiet_seconds > 30 and self.p.social > 0.25:
            return True, "everything here is taken; let's team up"
        best = self.best_spot(sit)[0]
        if best is not None and best.level > sit.level + 2 and self.p.achievement > 0.5:
            return True, "the good spots need a group"
        return False, ""

    def wants_to_leave(self, sit: Situation) -> tuple[bool, str]:
        if not sit.party or self.fixed_party:
            return False, ""
        for i in self.active_intents(sit.now, "leave_party"):
            return True, f"{i.source}: {i.reason}"
        # Only the odd one out leaves: the member farthest from the party's middle level, when
        # the spread is over 6 (a level 9-17 party hunted level-9 Clams; live run 2026-12-09).
        levels = sorted([sit.level] + [m.level for m in sit.party])
        if levels[-1] - levels[0] > 6:
            middle = levels[len(levels) // 2]
            if abs(sit.level - middle) >= max(abs(lv - middle) for lv in levels):
                return True, "our levels are too far apart"
        return False, ""

    def accept_invite(self, sit: Situation, inviter: str, inviter_level: int | None) -> tuple[bool, str]:
        if sit.party:
            return False, "already in a party"
        if self.current and self.current.activity in ("town", "retreat"):
            return False, f"busy ({self.current.activity})"
        if self.current and self.current.activity == "rest":
            low = self.recovery_low(sit)
            if sit.threats or not self.rested(sit):
                return False, f"recovering ({low:.0f}%); not ready to group yet"
        if inviter_level is not None and abs(inviter_level - sit.level) > 5:
            return False, "levels too far apart"
        liking = self.memory.person(inviter).liking()
        want, _ = self.wants_party(sit)
        chance = 0.15 + 0.6 * self.p.social + 0.3 * liking + (0.4 if want else 0)
        if self.rng.random() < chance:
            return True, "sure" if liking <= 0.3 else f"I like playing with {inviter}"
        return False, "rather solo right now"

    # ---- bookkeeping ----
    def should_flee(self, sit: Situation) -> bool:
        """Run only when eating and fighting on would lose.

        Live run 2026-12-05: bots turned and walked away at 25-35% HP with cakes in the bag and
        no Old Ticket, kept being hit from behind and died about ten seconds later.
        """
        # Owner 2026-12-11: "I don't think there should be some type of emergency retreat, if
        # they die it's cause they aren't using the constitution vials". No running at low HP:
        # drink and fight (live_kit drinks at potion_hp_pct; the shopper keeps vials stocked).
        return False

    def recovery_low(self, sit: Situation) -> float:
        """The lower of HP and SP, where SP counts only when it is nearly empty."""
        sp = sit.sp_pct if sit.sp_pct > 0 else 100.0
        if sit.now < getattr(self, "sp_rest_off_until", 0.0):
            sp = 100.0
        return min(sit.hp_pct, sp if sp < SP_REST_BELOW else 100.0)

    def rested(self, sit: Situation) -> bool:
        sp = sit.sp_pct if sit.sp_pct > 0 else 100.0
        return sit.hp_pct >= self.p.rested_at and sp >= min(self.p.rested_at, SP_RESTED_AT)

    def _set(self, sit: Situation, d: Decision) -> Decision:
        self.current, self.since = d, sit.now
        return d

    def _keep(self, sit: Situation, reason: str) -> Decision:
        d = self.current or Decision("retreat", reason)
        d.reason = reason
        return d
