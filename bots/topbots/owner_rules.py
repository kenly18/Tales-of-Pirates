"""Rules the owner teaches from the Control Room, read by every character while it plays.

The owner's word beats the built-in judgement (CONTROL-ROOM-PLAN 6.2), but never the server's
own limits: a "junk" item that cannot be traded is still not sold to a shop, only discarded when
the bag is full and the server allows deleting it.

File: <data_dir>/owner-rules/items.json
    {"items": {"1705": {"rule": "junk", "name": "Octopus Ink", "why": "...", "by": "Kenly",
                        "at": "2026-12-09T04:30:00+00:00"}}}

The file is re-read when it changes (checked at most every RELOAD_EVERY seconds), so a rule
saved in the Control Room reaches running characters without a restart.
"""
from __future__ import annotations

import json
import threading
import time
from pathlib import Path

ITEM_RULES = ("junk", "keep")
RELOAD_EVERY = 30.0


class OwnerRules:
    def __init__(self, data_dir: str | Path | None, clock=time.monotonic):
        self.path = Path(data_dir) / "owner-rules" / "items.json" if data_dir else None
        self.clock = clock
        self._items: dict[int, str] = {}
        self._mtime: float | None = None
        self._checked = -1e18
        self._lock = threading.Lock()

    def _refresh(self) -> None:
        now = self.clock()
        if self.path is None or now - self._checked < RELOAD_EVERY:
            return
        with self._lock:
            self._checked = now
            try:
                mtime = self.path.stat().st_mtime
            except OSError:
                self._items, self._mtime = {}, None
                return
            if mtime == self._mtime:
                return
            try:
                data = json.loads(self.path.read_text(encoding="utf-8"))
                items = {}
                for key, entry in (data.get("items") or {}).items():
                    rule = str((entry or {}).get("rule", "")).casefold()
                    if rule in ITEM_RULES and str(key).isdigit():
                        items[int(key)] = rule
            except (OSError, ValueError, AttributeError):
                return                       # a half-written file: keep the last good rules
            self._items, self._mtime = items, mtime

    def item_rule(self, item_id: int) -> str | None:
        """'junk', 'keep' or None (no rule: the built-in judgement decides)."""
        self._refresh()
        return self._items.get(int(item_id))

    def junk(self, item_id: int) -> bool:
        return self.item_rule(item_id) == "junk"

    def keep(self, item_id: int) -> bool:
        return self.item_rule(item_id) == "keep"
