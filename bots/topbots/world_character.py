"""Minimal character record for the model-owned orders path.

This deliberately does not inherit the scripted LiveCharacter/PartyMember stack. The
character's model owns goals and choices; this record only keeps its connection, identity
seed and runner status together.
"""
from __future__ import annotations

from .personality import Profile


class WorldCharacter:
    def __init__(self, conn, events=None):
        self.conn = conn
        self.name = conn.me().name
        self.profile = Profile.for_name(self.name)
        self.events = events
        self.offline = False
        self.character_ai_status = {"enabled": False, "provider": None,
                                    "last_result": "waiting for character mind"}
        self.executor = None
        self.areas = lambda: []
        self.session_started = conn.now()
        if events is not None:
            events.log(self.name, "world_character_ready", profile=self.profile.summary(),
                       traits={key: getattr(self.profile, key) for key in
                               ("achievement", "social", "immersion", "caution", "aggression",
                                "chattiness", "patience")})

    def replace_connection(self, conn) -> None:
        self.conn = conn
        self.offline = False
        self.session_started = conn.now()

    def save(self) -> None:
        """Identity, memory, lessons, numbers and orders are saved by their own stores."""


