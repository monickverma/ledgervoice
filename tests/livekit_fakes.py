"""Simple fakes for the LiveKit classes used by `app/livekit_worker.py`.

They record calls only. They don't play audio, run a model, detect interruptions or prove
compatibility with the real LiveKit packages.
"""

from __future__ import annotations

from types import SimpleNamespace

from app import livekit_worker


class FakeAgent:
    def __init__(self, instructions: str) -> None:
        self.instructions = instructions
        self.session = None


class FakeRunContext:
    def __class_getitem__(cls, _item):
        return cls

    def __init__(self, userdata) -> None:
        self.userdata = userdata


class FakeSession:
    def __init__(self, userdata) -> None:
        self.userdata = userdata
        self.spoken_fillers: list[tuple[str, bool]] = []
        self.replies: list[str] = []

    def say(self, text: str, allow_interruptions: bool = False) -> None:
        self.spoken_fillers.append((text, allow_interruptions))

    async def generate_reply(self, instructions: str) -> None:
        self.replies.append(instructions)


def build_agents(monkeypatch, ledger):
    """Build the worker's three agent classes with the fakes in place of LiveKit."""
    monkeypatch.setattr(
        livekit_worker,
        "_require_livekit",
        lambda: (
            FakeAgent,
            FakeSession,
            object,
            FakeRunContext,
            object,
            object,
            lambda fn: fn,
            *[SimpleNamespace() for _ in range(5)],
        ),
    )
    return livekit_worker.build_livekit_agents(ledger=ledger)
