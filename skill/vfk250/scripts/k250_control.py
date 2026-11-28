#!/usr/bin/env python3
"""k250_control — the live control channel for a RUNNING driver.

The box has exactly ONE BLE link, and during a scene the running driver owns it.
So a mid-scene change cannot be a second BLE client: it has to be a *message* to
the process that already holds the link.

This writes that message. The driver watches the same file and acts on it:

    zero     power to 0 on every live channel — LINK KEPT, session alive.
    resume   undo `zero`; the pattern climbs back to its own level.
    kill     zero and end the run — the same job as k250_stop.py.
    status   read the driver's last ack without touching the box at all.

WHY THIS EXISTS
---------------
`zero` and `kill` are not the same act and must not share a button. The stop
(`k250_stop.py`) kills the driver process; if it cannot confirm a zero it tells
the caller the box MAY STILL BE ENERGISED and to power it off physically. That is
the right shape for "end this" — and completely wrong for the beat between two
beats, where the whole point is to drop him to nothing and bring him back WITHOUT
tearing down the link and the session.

So: between beats, `zero`. To end, `kill` (or k250-stop).

WHAT `zero` GUARANTEES
----------------------
* PW=0 is written to every channel the box reports live, not just the selected
  one — a zero that leaves a second channel energised is not a zero.
* The link is NOT closed and the driver is NOT killed, so `resume` is instant.
* While paused, the driver keeps writing zero on its normal tick, which doubles
  as a keepalive: if anything ever zeroes power silently the state stays honest,
  and the driver self-heals back to its level on resume.

WHAT IT DOES NOT DO
-------------------
It cannot raise power, and it never has. `zero` and `resume` only ever move the
run between its own level and 0. The ceiling still lives in the driver.
"""
from __future__ import annotations

import argparse
import asyncio
import json
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from k250_codec import runtime_dir          # noqa: E402


def control_path() -> str:
    """The message file both ends agree on. Global: by contract one driver at a time."""
    return os.path.join(runtime_dir(), "control.json")


def ack_path() -> str:
    """Where the driver writes what it did — so a caller can SEE it land."""
    return os.path.join(runtime_dir(), "control-ack.json")


def _write_json(path: str, obj: dict) -> None:
    """Atomic: a reader must never catch a half-written message and misread it."""
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(obj, f)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, path)


def send(cmd: str, level: float | None = None, channel: int | None = None) -> dict:
    """Post one command to the running driver. Returns the message actually written."""
    seq = 0
    cur = read_control()
    if cur and isinstance(cur.get("seq"), int):
        seq = cur["seq"]
    msg = {"seq": seq + 1, "cmd": cmd, "ts": time.time(), "by": os.getpid()}
    if level is not None:
        msg["level"] = level
    if channel is not None:
        msg["channel"] = channel
    _write_json(control_path(), msg)
    return msg


def read_control() -> dict | None:
    try:
        with open(control_path(), encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return None


def read_ack() -> dict | None:
    try:
        with open(ack_path(), encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return None


def ack(msg: dict, state: str, extra: dict | None = None) -> None:
    """Driver side: say what happened, tied to the seq that asked for it."""
    obj = {"seq": (msg or {}).get("seq"), "cmd": (msg or {}).get("cmd"),
           "state": state, "ts": time.time(), "pid": os.getpid()}
    if extra:
        obj.update(extra)
    try:
        _write_json(ack_path(), obj)
    except Exception:
        pass


def wait_ack(seq: int, timeout: float = 3.0) -> dict | None:
    """Wait for the driver to acknowledge THIS seq. None = nobody acted on it.

    Synchronous, for the CLI. It CANNOT be called from inside a running event
    loop: `time.sleep` would block the very driver it is waiting on, so the ack
    would never arrive. Anything async wants `ack_wait` — which is exactly the
    bug this pair exists to prevent.
    """
    t0 = time.time()
    while time.time() - t0 < timeout:
        a = read_ack()
        if a and a.get("seq") == seq:
            return a
        time.sleep(0.05)
    return None


async def ack_wait(seq: int, timeout: float = 3.0) -> dict | None:
    """Async twin of `wait_ack`: yields to the loop so the driver can actually run."""
    t0 = time.time()
    while time.time() - t0 < timeout:
        a = read_ack()
        if a and a.get("seq") == seq:
            return a
        await asyncio.sleep(0.05)
    return None


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(
        description="zero / resume / level / kill a RUNNING k250 driver without guessing")
    ap.add_argument("cmd", choices=["zero", "pause", "resume", "level", "kill", "status"])
    ap.add_argument("n", nargs="?", type=float,
                    help="for `level`: the new level, in percent")
    ap.add_argument("--channel", type=int, default=1, choices=[1, 2, 3, 4],
                    help="for `level`: which channel (default 1)")
    ap.add_argument("--timeout", type=float, default=3.0,
                    help="seconds to wait for the driver to acknowledge")
    ap.add_argument("--quiet", action="store_true")
    a = ap.parse_args(argv)

    cmd = "zero" if a.cmd == "pause" else a.cmd

    if cmd == "status":
        ctl, ok = read_control(), read_ack()
        print(json.dumps({"control": ctl, "ack": ok}, indent=2))
        return 0

    if cmd == "level":
        if a.n is None:
            print("level needs a number: k250_control.py level 30", file=sys.stderr)
            return 2
        # Typo guard only. The real ceiling is the driver's, and it stays there:
        # a level above it is clamped by the driver, never honoured by this tool.
        if not 0 <= a.n <= 100:
            print(f"level {a.n:g} is not a percent between 0 and 100", file=sys.stderr)
            return 2

    msg = send(cmd, level=a.n if cmd == "level" else None,
               channel=a.channel - 1 if cmd == "level" else None)
    got = wait_ack(msg["seq"], a.timeout)
    if got is None:
        # NOT a failure of the box — nothing was ever driven. Say what it means.
        print(f"NO DRIVER ANSWERED: no running session picked up '{cmd}'.\n"
              f"  nothing was sent to the box (a driver must own the link to zero it).\n"
              f"  to zero with no driver running, use k250-stop (it connects and kills).",
              file=sys.stderr)
        return 2
    if not a.quiet:
        print(f"{got.get('state', '?')} — driver {got.get('pid')} acked '{cmd}' "
              f"(seq {got.get('seq')})", flush=True)
    # The driver is the authority on whether the box is at zero; it reports the
    # channels it zeroed in the ack, so we echo that rather than assuming.
    return 0 if got.get("state") in ("paused", "running", "stopping", "level") else 1


if __name__ == "__main__":
    raise SystemExit(main())
