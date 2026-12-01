#!/usr/bin/env python3
"""Capture and diff every pattern's MA stream, as the BOX receives it.

Built to prove the 3.0.0 axis refactor was a no-op: 80 call sites across 65 patterns had
their MA values rewritten from a 0..2500 engine axis onto the box's own 0..100, and the
only acceptable outcome was that the box receives the same numbers afterwards. The diff
caught two real bugs that reading the code would not have (see CHANGELOG 3.0.0), so the
tool stays for the next time an axis moves:

    python3 tools/ma_stream_diff.py /tmp/before.json
    ...change the axis...
    python3 tools/ma_stream_diff.py /tmp/after.json
    python3 tools/ma_stream_diff.py --diff /tmp/before.json /tmp/after.json

It drives every pattern against a fake box with a virtual clock and a fixed RNG seed, so
a run is seconds, needs no radio, and is reproducible. Differences are the point: read
each one and say why it is allowed to differ.
"""

import asyncio
import json
import os
import random
import sys

SCRIPTS = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                       "skill", "vfk250", "scripts")
sys.path.insert(0, SCRIPTS)

import k250_play as play                                    # noqa: E402

SECS = 30.0
BASE, PEAK = 20.0, 60.0


class FakeClock:
    """Monotonic-ish clock that advances on every read, so a 30 s pattern is instant."""

    def __init__(self, start=1000.0, step=0.05):
        self.t = start
        self.step = step

    def time(self):
        self.t += self.step
        return self.t


class FakeBox:
    def __init__(self):
        self.ma = []
        self.pw = []
        self.sel = 0

    async def send(self, obj):
        if "MA" in obj:
            self.ma.append(str(obj["MA"]))
        if "PW" in obj:
            self.pw.append(str(obj["PW"]))
        if "AC" in obj:
            self.sel = int(obj["AC"])

    async def read_pw(self, timeout=1.5):
        return 0.0


async def capture_one(name):
    real_time, real_sleep = play.time, asyncio.sleep
    clock = FakeClock()

    async def instant(_secs):
        await real_sleep(0)

    play.time = clock
    play.asyncio.sleep = instant
    try:
        random.seed(1234)                 # same dice every run, both sides of the diff
        box = FakeBox()
        pl = play.Player(box, 100.0)
        pl.channels = [0]
        pl.deadline = clock.t + SECS      # `expired()` is the loop's exit
        try:
            await play.PATTERNS[name](pl, BASE, PEAK, SECS)
        except Exception as e:            # a pattern that cannot run is itself a finding
            return {"error": f"{type(e).__name__}: {e}", "ma": box.ma}
        return {"ma": box.ma}
    finally:
        play.time, play.asyncio.sleep = real_time, real_sleep


async def main(out_path):
    names = sorted(play.PATTERNS)
    out = {}
    for n in names:
        out[n] = await capture_one(n)
    with open(out_path, "w", encoding="utf-8") as fh:
        json.dump(out, fh, indent=1, sort_keys=True)
    ok = sum(1 for v in out.values() if "error" not in v)
    empty = [n for n, v in out.items() if not v.get("ma")]
    print(f"captured {len(out)} patterns -> {out_path}")
    print(f"  ran clean : {ok}/{len(out)}")
    if empty:
        print(f"  wrote NO MA ({len(empty)}): {', '.join(empty)}")
    errs = {n: v["error"] for n, v in out.items() if "error" in v}
    for n, e in errs.items():
        print(f"  ERROR {n}: {e}")
    return 0


def diff(a_path, b_path):
    a = json.load(open(a_path, encoding="utf-8"))
    b = json.load(open(b_path, encoding="utf-8"))
    same = diff_tot = 0
    for name in sorted(set(a) | set(b)):
        va, vb = a.get(name), b.get(name)
        if va is None or vb is None:
            print(f"  MISSING  {name}")
            diff_tot += 1
            continue
        if va.get("error") != vb.get("error"):
            print(f"  ERROR CHANGED {name}: {va.get('error')} -> {vb.get('error')}")
            diff_tot += 1
            continue
        if va.get("ma") == vb.get("ma"):
            same += 1
        else:
            diff_tot += 1
            print(f"  DIFFERS  {name}")
            print(f"     before: {va.get('ma')[:24]}")
            print(f"     after : {vb.get('ma')[:24]}")
    print(f"\n{same} patterns write the IDENTICAL MA stream, {diff_tot} differ")
    return 1 if diff_tot else 0


if __name__ == "__main__":
    if sys.argv[1] == "--diff":
        raise SystemExit(diff(sys.argv[2], sys.argv[3]))
    raise SystemExit(asyncio.run(main(sys.argv[1])))
