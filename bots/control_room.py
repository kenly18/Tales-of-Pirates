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

from control_room_data import (alerts, character_state, event_key, event_label, read_json,
                               recent_events, recent_feedback, recent_trace, record_feedback,
                               world_state)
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
if names:
    name = st.selectbox("Inspect character", names, key="control_room_character")
    snaps = st.session_state.setdefault("snapshots", {})
    if st.button("Refresh this character") or name not in snaps:
        snaps[name] = {"at": time.time(), "state": character_state(data, name),
                       "events": recent_events(data, name, 80), "trace": recent_trace(data, name, 300)}
    snap = snaps[name]
    ch, events, trace = snap["state"], snap["events"], snap["trace"]
    st.caption(f"Showing {name} as of {datetime.fromtimestamp(snap['at']).strftime('%H:%M:%S')}. "
               "The roster above keeps updating; press Refresh for this character's latest.")
    decision = ch.get("decision") or {}
    a, b, c, d = st.columns(4)
    a.metric("Level", ch.get("level", "?"))
    b.metric("HP", f"{ch.get('hp_pct', '?')}%")
    c.metric("Bag", ch.get("bag", "?"))
    d.metric("Position", str(ch.get("position", "?")))
    st.write(f"**{decision.get('activity', 'Unknown')}** — {decision.get('reason', 'No reason recorded')}")
    st.caption(f"Map: {ch.get('map', '?')} · Job: {ch.get('job', '?')} · Target: {ch.get('target', '?')} · Party: {', '.join(ch.get('party') or []) or 'solo'}")
    st.caption(f"XP: {ch.get('xp', '?')} / {ch.get('xp_next', '?')} · SP: {ch.get('sp_pct', '?')}% · Gold: {ch.get('gold', '?')} · Cakes: {ch.get('cake_count', '?')}")
    if trace:
        hp = [row.get("features", {}).get("hp_fraction", 0) * 100 for row in trace]
        xp = [row.get("state", {}).get("xp", 0) for row in trace]
        left, right = st.columns(2)
        left.line_chart({"HP %": hp}, height=170)
        right.line_chart({"XP counter": xp}, height=170)
        positions = [(r.get("state", {}).get("x"), r.get("state", {}).get("y")) for r in trace]
        positions = [(x, y) for x, y in positions if x is not None and y is not None]
        if positions:
            st.scatter_chart({"x": [x for x, _ in positions], "y": [y for _, y in positions]}, x="x", y="y", height=220)
    else:
        st.caption("Position and XP history appear when [manager] rl_trace = true in world.toml.")

    with st.expander("Recent decisions and server events", expanded=True):
        st.dataframe([{"Time": e.get("ts"), "Event": e.get("type"),
                       "Activity": e.get("activity"), "Reason": e.get("reason") or e.get("why"),
                       "Detail": str(e.get("to") or e.get("spot") or e.get("status") or "")}
                      for e in reversed(events[-40:])], hide_index=True, width="stretch")
    with st.expander("Career and command acknowledgments"):
        career = ch.get("career") or {}
        st.write(f"Focus: {career.get('focus', 'not recorded')}")
        st.dataframe(career.get("steps") or [], hide_index=True, width="stretch")
        st.json(read_json(data / "intents" / f"{name}.ack.json"))
    with st.expander("Character, stats, skills, equipment, and bag", expanded=True):
        st.write(f"**Personality:** {ch.get('profile', '?')}")
        st.json(ch.get("traits") or {})
        st.write(f"**Stats:** {ch.get('stats') or {}} · Unspent stat points: {ch.get('stat_points', '?')}")
        st.write(f"**Skill points:** {ch.get('skill_points', '?')} free, {ch.get('reserved_skill_points', '?')} reserved")
        st.write(f"**Default attack skill:** {ch.get('default_skill', '?')}")
        x, y, z = st.columns(3)
        x.dataframe(ch.get("skills") or [], hide_index=True, width="stretch")
        y.dataframe(ch.get("equipment") or [], hide_index=True, width="stretch")
        z.dataframe(ch.get("bag_items") or [], hide_index=True, width="stretch", height=320)
        st.write("**Best grounds**")
        st.dataframe(ch.get("best_spots") or [], hide_index=True, width="stretch")
        st.write("**Recent memories**")
        st.json(ch.get("recent") or [])

    st.subheader("Your correction")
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
            st.dataframe([{"Time": r.get("ts"), "Type": r.get("label"), "Status": r.get("status"),
                           "Observation": r.get("note"), "Event": (r.get("anchor_event") or {}).get("type")}
                          for r in reversed(saved_feedback)], hide_index=True, width="stretch")

    st.subheader("Guide this character")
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

