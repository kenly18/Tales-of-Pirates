"""Local owner dashboard: streamlit run control_room.py -- --world world.toml."""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

import streamlit as st

from control_room_data import (EVENT_GROUPS, ITEM_RULE_WORDS, alerts, bag_rows, read_item_rules, set_item_rule, character_state, character_today,
                               equipment_rows, event_key, event_label, map_points, personality_words,
                               raw_log_lines, read_json, recent_events, recent_feedback, recent_trace,
                               record_feedback, skill_rows, stat_build, stat_rows, timeline, world_state)
from manage import data_dir
from topbots.manager import read_lease
from topbots.report import world_report

HERE = Path(__file__).resolve().parent
OWNER = "Kenly"
OWNER_LEASES = {"Kenly", "Owner"}
parser = argparse.ArgumentParser()
parser.add_argument("--world", type=Path, default=Path(os.environ.get("CONTROL_ROOM_WORLD", HERE / "world.toml")))
args, _ = parser.parse_known_args()
world_file = args.world.resolve()
data = data_dir(world_file)


def manager_command(*parts: str) -> tuple[bool, str]:
    result = subprocess.run([sys.executable, str(HERE / "manage.py"), "--world", str(world_file), *parts],
                            cwd=HERE, capture_output=True, text=True, timeout=10, check=False)
    return result.returncode == 0, (result.stdout + result.stderr).strip()


st.set_page_config(page_title="Tales of Pirates Control Room", layout="wide")
st.title("Tales of Pirates · Control Room")
st.caption("Local live supervision. Commands go through manage.py and the character's validated intent box.")


def stop_characters(manager: str) -> None:
    """Button callback: runs before the next rerun draws any widget, so resetting the confirm
    box here is allowed (setting it after the box was drawn raises in Streamlit; PR #29 review)."""
    success, message = manager_command("checkout", "--by", manager)
    st.session_state["stop_result"] = (success, message)
    st.session_state["confirm_stop"] = False


@st.fragment(run_every=None if os.environ.get("CONTROL_ROOM_TEST") else "3s")
def fleet_view():
    """The part that refreshes by itself: world status, lease and the roster with red flags.
    The character page below is a snapshot, so forms and choices there never shift while the
    owner is reading or typing (review of PR #28, problem 1)."""
    world, age = world_state(data)
    ok, manager, until, why = read_lease(data / "manager.json")
    live = age < 10 and ok
    names = sorted({b.get("bot") for b in world.get("online", []) if b.get("bot")})
    st.info(f"World {'LIVE' if live else 'STOPPED / STALE'} · state age {age:.0f}s · manager: {manager or 'none'}")
    if not ok:
        st.caption("Start the world with Start-World-50.bat. It holds the Owner lease while that window runs.")
        if st.button("Check in as Kenly for 2 hours", disabled=age >= 10):
            success, message = manager_command("checkin", "--by", OWNER, "--hours", "2", "--note", "owner control room")
            (st.success if success else st.error)(message)
    elif manager in OWNER_LEASES:
        if manager == OWNER and st.button("Renew Kenly manager check-in for 2 hours"):
            success, message = manager_command("checkin", "--by", OWNER, "--hours", "2", "--note", "owner control room")
            (st.success if success else st.error)(message)
        # Stopping every character takes two deliberate steps (review of PR #28, problem 3).
        sure = st.checkbox(f"Yes, stop all {len(world.get('online', []))} characters now",
                           key="confirm_stop")
        st.button("Check out and stop the characters", type="secondary", disabled=not sure,
                  on_click=stop_characters, args=(manager,))
    else:
        st.caption(f"{manager} holds the manager lease. This screen is read-only until that manager checks out.")
    if "stop_result" in st.session_state:
        success, message = st.session_state.pop("stop_result")
        (st.success if success else st.error)(message)
    if not names:
        st.warning("No character state yet. Start-World-50.bat must be running before this screen can supervise bots.")
        return
    if not st.session_state.get("page_has_characters"):
        # The page was drawn before any character was online, so the character panel below
        # is missing; this refresh only redraws the roster. Redraw the whole page once.
        st.session_state["page_has_characters"] = True
        st.rerun()

    rows = []
    watch = st.session_state.setdefault("alert_watch", {})
    now = time.time()
    for b in world.get("online", []):
        name = b.get("bot")
        if not name:
            continue
        ch = character_state(data, name)
        d = ch.get("decision") or {}
        hp = b.get("hp_pct")
        # Red flags (review of PR #28, problem 4): idle, back and forth, HP not recovering,
        # repeated deaths or stuck, no attack, unspent points, rejected orders.
        flags = alerts(name, ch, recent_events(data, name, 300, tail_bytes=65536),
                       read_json(data / "intents" / f"{name}.ack.json"), watch, now)
        rows.append({"Alert": " · ".join(flags), "Character": name, "Lv": b.get("level"), "HP %": hp,
                     "Activity": b.get("activity"), "Position": str(ch.get("position")),
                     "Bag": ch.get("bag") or "", "Goal / spot": d.get("spot"), "Reason": d.get("reason")})
    a, b, c = st.columns(3)
    a.metric("Characters in last snapshot", len(rows))
    b.metric("Needs attention", sum(bool(r["Alert"]) for r in rows))
    c.metric("Hunting", sum(r["Activity"] == "hunt" for r in rows))
    search = st.text_input("Filter overview by name, activity, or reason", key="control_room_filter")
    shown = [r for r in rows if not search or search.casefold() in " ".join(str(v) for v in r.values()).casefold()]
    shown.sort(key=lambda r: (not bool(r["Alert"]), r["HP %"] if isinstance(r["HP %"], (int, float)) else 999, r["Character"]))
    st.dataframe(shown, hide_index=True, width="stretch", height=420)
    with st.expander("One-hour fleet review"):
        if st.button("Generate report from character logs"):
            st.session_state["fleet_report"] = world_report(data / "logs", hours=1)
        report = st.session_state.get("fleet_report")
        if report is not None:
            st.caption("Snapshot generated on demand. Press the button again for current numbers.")
            st.dataframe([{"Character": n, "Online min": r.get("online_minutes"),
                           "Hunt %": r.get("share", {}).get("hunt", 0),
                           "Rest %": r.get("standing_around_pct", 0),
                           "Deaths/h": r.get("deaths_per_hour", 0),
                           "Stuck": r.get("stuck", 0), "Spots": r.get("spots", 0),
                           "Levels": r.get("levels", "?")}
                          for n, r in report.items()], hide_index=True, width="stretch")
            st.download_button("Download report JSON", json.dumps(report, indent=2),
                               file_name="bot-fleet-report.json", mime="application/json")


# Read once for the whole page: whether this full run draws the character panel.
world, _age = world_state(data)
names = sorted({b.get("bot") for b in world.get("online", []) if b.get("bot")})
st.session_state["page_has_characters"] = bool(names)

fleet_view()

# ---------------------------------------------------------------- one character (a snapshot)
CAREER_MARKS = {"done": "✅", "now": "▶️", "blocked": "⛔", "next": "·"}


def table(rows, **kw):
    if rows:
        st.dataframe(rows, hide_index=True, width="stretch", **kw)
    else:
        st.caption("Nothing recorded yet.")


def who_tab(name: str, ch: dict) -> None:
    left, right = st.columns([3, 2])
    with left:
        st.markdown(f"**{name}** is a **{ch.get('profile', '?')}** player.")
        for line in personality_words(ch.get("traits")) or ["An all-rounder: no trait stands out."]:
            st.markdown(f"- {line}")
        career = ch.get("career") or {}
        if career.get("class"):
            then = f", then **{career['then']}**" if career.get("then") else ""
            st.markdown(f"**Class plan:** **{career['class']}**{then}"
                        + (f" — {career['why']}" if career.get("why") else "")
                        + (f" (chosen by {career['chosen_by']})" if career.get("chosen_by") else ""))
        st.markdown(f"**Career focus:** {career.get('focus') or 'not recorded'}")
        table([{"": CAREER_MARKS.get(str(s.get("status")), "·"), "Step": s.get("step"), "Level": s.get("level"),
                "Status": s.get("status"), "Why": s.get("why")} for s in career.get("steps") or []])
        goals = ch.get("goals") or []
        if goals:
            st.markdown("**Goals right now**")
            table([{k: v for k, v in g.items()} for g in goals])
    with right:
        st.markdown("**Best grounds (from its memory)**")
        table([{"Ground": s.get("spot"), "XP/min": s.get("xp_per_min"), "Visits": s.get("visits"),
                "Deaths": s.get("deaths")} for s in ch.get("best_spots") or []])
        st.markdown("**Friends**")
        table([{"Name": f.get("name"), "Liking": f.get("liking")} for f in ch.get("friends") or []])
        ai = ch.get("character_ai") or {}
        st.markdown(f"**Character AI:** {'on (' + str(ai.get('model')) + ')' if ai.get('enabled') else 'off'}")
        if ai.get("last_plan"):
            st.caption(f"Last AI plan: {ai.get('last_plan')}")
    st.markdown("**Recent memories**")
    recent = ch.get("recent") or []
    table([{"When": datetime.fromtimestamp(m["t"]).strftime("%m-%d %H:%M") if isinstance(m.get("t"), (int, float)) else "",
            "Kind": m.get("kind"), "Memory": m.get("text")} if isinstance(m, dict) else {"Memory": m}
           for m in reversed(recent)])
    with st.expander("Personality numbers (0 = low, 1 = high)"):
        table([{"Trait": k, "Value": v} for k, v in (ch.get("traits") or {}).items()])


def stats_tab(ch: dict) -> None:
    stats = stat_rows(ch)
    cols = st.columns(max(1, len(stats)) if stats else 1)
    for col, (label, v) in zip(cols, stats):
        col.metric(label, v)
    if not stats:
        st.caption("Stats appear once this character's runner reports them.")
    build, shares = stat_build(ch)
    if build:
        st.caption(f"New points go to the {build} build: "
                   + ", ".join(f"{k} {v}%" for k, v in shares.items())
                   + ". A Book of Stat Reset in the bag is read when points sit in the wrong stats.")
    a, b, c = st.columns(3)
    a.metric("Unspent stat points", ch.get("stat_points", "?"))
    free, reserved = ch.get("skill_points"), ch.get("reserved_skill_points") or 0
    b.metric("Free skill points", free if free is not None else "?")
    c.metric("Reserved for books", reserved)
    st.markdown("**Skills learned**")
    table(skill_rows(ch))
    skill = ch.get("default_skill")
    if skill == 0:
        st.error("No basic attack: the weapon it holds gives no attack skill (e.g. a tool, not a weapon).")
    else:
        st.caption(f"Basic attack skill: {skill if skill is not None else 'not reported'}")


def gear_tab(ch: dict) -> None:
    left, right = st.columns([2, 3])
    with left:
        st.markdown("**Equipment**")
        table(equipment_rows(ch))
        if ch.get("default_skill") == 0:
            st.error("The weapon gives no basic attack.")
    with right:
        rules = read_item_rules(data)
        rows = bag_rows(ch, rules=rules)
        st.markdown(f"**Bag** · {ch.get('bag', '?')} slots used · {ch.get('cake_count', 0)} cakes · "
                    f"{ch.get('gold', '?')} gold")
        kinds = sorted({r["What it is"] for r in rows})
        pick = st.multiselect("Show", kinds, default=kinds, key=f"bag_kinds_{ch.get('bot')}") if kinds else []
        table([r for r in rows if r["What it is"] in pick], height=420)
    item_rules_panel(ch, rules)


def item_rules_panel(ch: dict, rules: dict) -> None:
    """Teach every character what to do with an item (owner-rules/items.json, read live)."""
    st.markdown("**Teach: what should every character do with these items?**")
    bag = {r["ID"]: r["Item"] for r in bag_rows(ch) if r.get("ID") is not None}
    choices = sorted(set(bag) | set(rules), key=lambda i: str(bag.get(i) or rules.get(i, {}).get("name", i)))
    if not choices:
        st.caption("Nothing in this bag yet.")
        return
    with st.form(f"item_rules_{ch.get('bot')}"):
        picked = st.multiselect(
            "Items", choices,
            format_func=lambda i: f"{bag.get(i) or rules.get(i, {}).get('name', i)} (#{i})"
                                  + (f" · now {rules[i]['rule']}" if i in rules else ""))
        rule = st.radio("Rule for every character", ["junk", "keep", None], horizontal=True,
                        format_func=lambda r: ITEM_RULE_WORDS[r])
        why = st.text_input("Why? (it helps us fix the general rule, not just this item)", max_chars=300)
        saved = st.form_submit_button("Save rule")
    if saved:
        if not picked:
            st.error("Pick at least one item.")
        elif rule is not None and not why.strip():
            st.error("Say why, so the fix can cover items like it too.")
        else:
            for item_id in picked:
                set_item_rule(data, item_id, bag.get(item_id) or rules.get(item_id, {}).get("name", ""),
                              rule, why, OWNER)
            st.success(f"Saved for every character: {', '.join(bag.get(i) or str(i) for i in picked)} → "
                       f"{ITEM_RULE_WORDS[rule]}. They follow it within a minute.")
    if rules:
        with st.expander(f"All your item rules ({len(rules)})"):
            table([{"Item": r.get("name"), "ID": i, "Rule": ITEM_RULE_WORDS[r.get("rule")], "Why": r.get("why"),
                    "By": r.get("by"), "When": r.get("at")} for i, r in sorted(rules.items())])


def today_tab(name: str, today: dict, trace: list) -> None:
    if not today:
        st.caption("No log for this character yet.")
        return
    st.caption(f"From its log for {today.get('day')} (log days run on UTC, so a day starts at 7 PM New York "
               "time in winter). Same numbers as `manage.py report`.")
    a, b, c, d, e, f = st.columns(6)
    a.metric("Online", f"{today.get('online_minutes', 0)} min")
    b.metric("Levels", today.get("levels", "?"))
    c.metric("Hunting", f"{(today.get('share') or {}).get('hunt', 0)}%")
    d.metric("Standing around", f"{today.get('standing_around_pct', 0)}%")
    e.metric("Deaths", today.get("deaths", 0))
    f.metric("Stuck", today.get("stuck", 0))
    g, h, i, j = st.columns(4)
    g.metric("Grounds hunted", today.get("spots", 0))
    h.metric("In a party", f"{today.get('party_pct', 0)}%")
    i.metric("Cakes bought", today.get("cakes_bought", 0))
    j.metric("Junk stacks sold", today.get("stacks_sold", 0))
    left, right = st.columns(2)
    with left:
        share = today.get("share") or {}
        if share:
            st.markdown("**Where the time went (%)**")
            st.bar_chart({"%": share}, height=220)
        st.markdown("**Grounds it hunted most (decisions)**")
        table([{"Ground": k, "Times chosen": n} for k, n in today.get("top_spots") or []])
    with right:
        for title, key in (("Skills learned", "learned"), ("Chests opened", "opened"),
                           ("Career steps done", "career_done"), ("What held it back", "struggles")):
            items = [x for x in today.get(key) or [] if x]
            st.markdown(f"**{title}:** " + (", ".join(map(str, items)) if items else "none"))
        stalls = today.get("stalls") or {}
        st.markdown("**HP stalls:** " + (", ".join(f"{k} ×{v}" for k, v in stalls.items()) or "none"))
        orders = dict(today.get("orders") or {})
        st.markdown("**Your orders:** " + (", ".join(f"{k} {v}" for k, v in orders.items()) or "none"))
    if trace:
        st.markdown("**HP and XP over the last few minutes**")
        x, y = st.columns(2)
        x.line_chart({"HP %": [r.get("features", {}).get("hp_fraction", 0) * 100 for r in trace]}, height=170)
        y.line_chart({"XP": [r.get("state", {}).get("xp", 0) for r in trace]}, height=170)


def timeline_tab(name: str, rows: list[dict]) -> None:
    groups = list(EVENT_GROUPS) + ["Other"]
    a, b = st.columns([3, 2])
    pick = a.multiselect("Kinds", groups, default=[g for g in groups if g != "Session"], key=f"tl_kinds_{name}")
    text = b.text_input("Search", key=f"tl_search_{name}", placeholder="e.g. snail, died, town")
    shown = [r for r in rows if r["Kind"] in pick
             and (not text or text.casefold() in (r["Event"] + " " + r["What happened"]).casefold())]
    st.caption(f"{len(shown)} of {len(rows)} events, newest first.")
    table([{k: v for k, v in r.items() if k != "_key"} for r in shown], height=520,
          column_config={"What happened": st.column_config.TextColumn(width="large")})


def raw_tab(name: str) -> None:
    n = st.select_slider("Lines", [50, 100, 200, 500], value=200, key=f"raw_n_{name}")
    lines = raw_log_lines(data, name, n)
    st.caption(f"The last {len(lines)} lines of {name}'s log, exactly as written (newest at the bottom).")
    st.code("\n".join(lines) or "(empty)", language="json", line_numbers=True)
    st.download_button("Download these lines", "\n".join(lines), file_name=f"{name}-log-tail.jsonl")


def teach_tab(name: str, ch: dict, events: list, snap: dict) -> None:
    st.markdown("**Your correction**")
    with st.form(f"feedback_{name}"):
        # Events are named by a stable key from this snapshot, so the one picked is the one
        # saved, whatever the log does meanwhile (review of PR #28, problem 1).
        by_key = {event_key(e): e for e in reversed(events[-30:])}
        chosen = st.selectbox("Attach a specific event", list(by_key),
                              format_func=lambda k: event_label(by_key[k]),
                              key=f"anchor_{name}_{int(snap['at'])}") if by_key else None
        label = st.selectbox("What did you see?", ["stuck", "wrong_target", "unsafe_route", "inventory", "good_decision", "other"])
        note = st.text_area("What should the character have done?", max_chars=1000)
        submitted = st.form_submit_button("Save observation")
    if submitted:
        if note.strip():
            record_feedback(data, name, label, note, ch, events,
                            anchor_event=by_key.get(chosen) if chosen is not None else None)
            st.success("Saved with this character's state and recent events.")
        else:
            st.error("Describe what the character should have done before saving.")
    saved_feedback = recent_feedback(data, name)
    if saved_feedback:
        with st.expander(f"Saved owner observations ({len(saved_feedback)} recent)"):
            table([{"Time": r.get("ts"), "Type": r.get("label"), "Status": r.get("status"),
                    "Observation": r.get("note"), "Event": (r.get("anchor_event") or {}).get("type")}
                   for r in reversed(saved_feedback)])

    st.markdown("**Guide this character**")
    ok, manager, _until, _why = read_lease(data / "manager.json")
    can_steer = ok and _age < 10 and manager in OWNER_LEASES
    area_keys = [a.get("key") for a in world.get("areas", {}).get(ch.get("map"), []) if a.get("key")]
    with st.form(f"guide_{name}"):
        verb = st.selectbox("Action", ["prefer_spot", "avoid_spot", "go_to_town", "retreat", "seek_party", "leave_party"])
        spot = st.selectbox("Hunting area", area_keys or ["No areas available"])
        reason = st.text_input("Reason to record", value="Owner correction from Control Room", max_chars=120)
        sent = st.form_submit_button("Send validated action", disabled=not can_steer)
    if sent and verb in ("prefer_spot", "avoid_spot") and not area_keys:
        st.error("This map has no hunting areas to choose from. Pick an action without an area.")
    elif sent:
        parts = ["tell", name, verb]
        if verb in ("prefer_spot", "avoid_spot"):
            parts.append(f"spot={spot}")
        parts.extend(["--by", manager, "--reason", reason, "--minutes", "30"])
        success, message = manager_command(*parts)
        if success:
            record_feedback(data, name, "other", reason, ch, events, {"verb": verb, "spot": spot if verb.endswith("spot") else None})
        (st.success if success else st.error)(message)
        st.caption("Your orders come before the AI and the character's own choice; only survival and the "
                   "server's limits come first. A character refuses an unsafe order; the roster flags it.")
    acks = read_json(data / "intents" / f"{name}.ack.json")
    st.markdown("**Answers to your orders**")
    table([{"Order": k, "Answer": v.get("status"), "Why": v.get("why"), "At": v.get("at")}
           for k, v in sorted(acks.items(), key=lambda kv: str(kv[1].get("at", "")), reverse=True)
           if isinstance(v, dict)])


def character_view() -> None:
    name = st.selectbox("Inspect character", names, key="control_room_character")
    snaps = st.session_state.setdefault("snapshots", {})
    if st.button("Refresh this character") or name not in snaps:
        snaps[name] = {"at": time.time(), "state": character_state(data, name),
                       "events": recent_events(data, name, 80), "trace": recent_trace(data, name, 300),
                       "timeline": timeline(data, name), "today": character_today(data, name)}
    snap = snaps[name]
    ch, events = snap["state"], snap["events"]
    st.caption(f"Showing {name} as of {datetime.fromtimestamp(snap['at']).strftime('%H:%M:%S')}. "
               "The roster above keeps updating; press Refresh for this character's latest.")
    decision = ch.get("decision") or {}
    cols = st.columns(8)
    for col, (label, value) in zip(cols, (
            ("Level", ch.get("level", "?")), ("Class", ch.get("job", "?")),
            ("HP", f"{ch.get('hp_pct', '?')}%"), ("SP", f"{ch.get('sp_pct', '?')}%"),
            ("Cakes", ch.get("cake_count", "?")), ("Gold", ch.get("gold", "?")),
            ("Bag", ch.get("bag", "?")), ("Map", ch.get("map", "?")))):
        col.metric(label, value)
    xp, xp_next = ch.get("xp"), ch.get("xp_next")
    if isinstance(xp, (int, float)) and isinstance(xp_next, (int, float)) and xp_next > 0:
        st.progress(min(1.0, xp / xp_next), text=f"XP {xp:,} / {xp_next:,}")
    flags = alerts(name, ch, events, read_json(data / "intents" / f"{name}.ack.json"),
                   st.session_state.setdefault("alert_watch", {}), time.time())
    if flags:
        st.error(" · ".join(flags))
    st.markdown(f"**Now:** {decision.get('activity', 'unknown')}"
                + (f" at **{decision['spot']}**" if decision.get("spot") else "")
                + f" — {decision.get('reason', 'no reason recorded')}")
    orders = ch.get("intents") or []
    st.caption(f"Target: {ch.get('target') or 'none'} · Party: {', '.join(ch.get('party') or []) or 'solo'}"
               + (" · Active orders: " + "; ".join(f"{i.get('source')}: {i.get('verb')} {i.get('args') or ''}"
                                                    for i in orders) if orders else ""))
    tabs = st.tabs(["Who", "Stats & skills", "Equipment & bag", "Today", "Timeline", "Raw log", "Teach & guide"])
    with tabs[0]:
        who_tab(name, ch)
    with tabs[1]:
        stats_tab(ch)
    with tabs[2]:
        gear_tab(ch)
    with tabs[3]:
        today_tab(name, snap["today"], snap["trace"])
    with tabs[4]:
        timeline_tab(name, snap["timeline"])
    with tabs[5]:
        raw_tab(name)
    with tabs[6]:
        teach_tab(name, ch, events, snap)


def map_view() -> None:
    import altair as alt
    maps = sorted({b.get("map") for b in world.get("online", []) if b.get("map")}
                  | set((world.get("areas") or {}).keys()))
    if not maps:
        st.caption("No maps reported yet.")
        return
    chosen = st.selectbox("Map", maps, key="map_choice")
    grounds, people = map_points(data, world, chosen)
    layers = []
    if grounds:
        layers.append(alt.Chart(alt.Data(values=grounds)).mark_square(size=160, opacity=0.35, color="#888").encode(
            x=alt.X("x:Q", title=None), y=alt.Y("y:Q", title=None, scale=alt.Scale(reverse=True)),
            tooltip=["label:N", "key:N", "spawns:Q"]))
        layers.append(alt.Chart(alt.Data(values=grounds)).mark_text(dy=-12, fontSize=10, color="#666").encode(
            x="x:Q", y=alt.Y("y:Q", scale=alt.Scale(reverse=True)), text="label:N"))
    if people:
        layers.append(alt.Chart(alt.Data(values=people)).mark_circle(size=90).encode(
            x="x:Q", y=alt.Y("y:Q", scale=alt.Scale(reverse=True)), color=alt.Color("activity:N"),
            tooltip=["label:N", "level:Q", "activity:N", "spot:N"]))
    if layers:
        st.altair_chart(alt.layer(*layers).properties(height=560).interactive(), use_container_width=True)
    st.caption("Grey squares are hunting grounds, dots are characters (colour = what they are doing). "
               "Scroll to zoom, drag to pan, hover for details. Positions are as of the last page refresh.")
    here = {}
    for p in people:
        here.setdefault(p.get("spot"), []).append(p["label"])
    table([{"Ground": g["label"], "Key": g["key"], "Characters there": ", ".join(here.get(g["key"], []))}
           for g in sorted(grounds, key=lambda g: g.get("level") or 0)])


if names:
    character_tab, map_tab = st.tabs(["Character", "Map"])
    with character_tab:
        character_view()
    with map_tab:
        map_view()
