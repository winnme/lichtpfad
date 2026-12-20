"""Private in-memory manufacturer model. No gateway or transport dependency."""

import secrets
import threading
import time
from copy import copy
from dataclasses import dataclass

import vendor_codec as codec


class Conflict(Exception):
    """No matching, current preview or no reliable baseline."""


@dataclass
class Lamp:
    field: int
    value: int | list[int]

    def exchange(self, packet):
        if packet == codec.get_pdu(self.field):
            return codec.status_pdu(self.field, self.value)
        width = len(codec.encode_value(self.field, self.value))
        value = codec.decode_value(self.field, packet[-width:])
        if packet != codec.set_pdu(self.field, value):
            raise ValueError
        self.value = value
        return None

    def read(self):
        try:
            value = codec.decode_status(
                self.field, self.exchange(codec.get_pdu(self.field))
            )
        except (ValueError, TimeoutError):
            return None
        return value


@dataclass
class Session:
    owner: str
    lamp: Lamp
    original: int | list[int]
    desired: int | list[int]
    expires: float
    drop_reply: bool
    attempted: bool = False
    restore_attempted: bool = False
    token: str = ""
    deadline: float = 0

    def values(self):
        return (
            (self.desired, self.original)
            if self.attempted
            else (self.original, self.desired)
        )

    def plan(self, key, now):
        before, target = self.values()
        if self.lamp.read() != before:
            raise Conflict
        field = self.lamp.field
        self.token = secrets.token_urlsafe(24)
        self.deadline = min(now + 90, self.expires)
        return {
            "simulation": True,
            "session": key,
            "token": self.token,
            "restore": self.attempted,
            "field": field,
            "before": copy(before),
            "target": copy(target),
            "get": codec.get_pdu(field).hex(),
            "set": codec.set_pdu(field, target).hex(),
        }


class Simulator:
    def __init__(self):
        self.sessions = {}
        self.lock = threading.Lock()

    def preview(self, owner, field, before, target, drop_reply):
        if before == target:
            raise ValueError
        codec.encode_value(field, before)
        codec.encode_value(field, target)
        with self.lock:
            now = time.monotonic()
            self.sessions = {k: s for k, s in self.sessions.items() if s.expires > now}
            if len(self.sessions) >= 128:
                raise Conflict
            key = secrets.token_urlsafe(24)
            state = Session(
                owner,
                Lamp(field, copy(before)),
                copy(before),
                copy(target),
                now + 900,
                drop_reply,
            )
            report = state.plan(key, now)
            self.sessions[key] = state
            return report

    def step(self, owner, session, token=None):
        key = session
        with self.lock:
            now = time.monotonic()
            state = self.sessions.get(key)
            if not state or state.owner != owner or now >= state.expires:
                raise Conflict
            if token is None:
                if not state.attempted:
                    raise Conflict
                if state.restore_attempted:
                    # An interrupted restore may already have succeeded. Never
                    # repeat it based on a missing acknowledgement alone.
                    current = state.lamp.read()
                    if current != state.original:
                        raise Conflict
                    del self.sessions[key]
                    return {
                        "simulation": True,
                        "restore": True,
                        "field": state.lamp.field,
                        "verified": True,
                        "actual": current,
                    }
                return state.plan(key, now)
            if not state.token or state.token != token or state.deadline <= now:
                raise Conflict
            # Consume before doing any work, even if the fresh read fails.
            state.token = ""
            before, target = state.values()
            if state.lamp.read() != before:
                raise Conflict
            restore = state.attempted
            state.attempted = True
            state.restore_attempted = restore
            field = state.lamp.field
            state.lamp.exchange(codec.set_pdu(field, target))
            actual = state.lamp.read()
            if not restore and state.drop_reply:
                actual = None
            verified = actual == target
            if restore and verified:
                del self.sessions[key]
            return {
                "simulation": True,
                "restore": restore,
                "field": field,
                "verified": verified,
                "actual": actual,
            }
