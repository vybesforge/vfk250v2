#!/usr/bin/env python3
"""The `speed` axis: one unit, one range, one direction.

Two things the docs got wrong at once, and both trip a small model:

  * the CLI advertised the axis as `0..10000` while the driver's own apex is
    `ma_top` = 2500. Everything above 2500 was accepted and then clamped by the
    driver, so `speed 8000` silently pinned the box at its top MA of 100 --
    "I sent 80% and the log says 100".
  * the prose stated a direction as fact while the box's direction is unresolved.

So this guards the contract:
  * the CLI takes the BOX's MA, 0..100, and converts to the driver axis (x25);
  * anything outside that range is REFUSED before a message is written;
  * the mapping is INVERTED and stays that way: engine 0 -> box MA 100 (buzziest) and
    engine ma_top -> box MA 0 (slowest). Direction settled on the box 2026-12-01.

No radio, no box.

Run: python3 tests/test_speed_axis.py
"""
import os
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "skill", "vfk250", "scripts"))

# Point the runtime dir at a scratch dir BEFORE importing, so this test can never
# touch a live session's control channel.
SCRATCH = tempfile.mkdtemp(prefix="k250-speed-test-")
os.environ["XDG_CACHE_HOME"] = SCRATCH

try:
    import bleak  # noqa: F401
except ModuleNotFoundError:
    sys.modules["bleak"] = type(sys)("bleak")
    sys.modules["bleak"].BleakClient = object

import k250_control as control          # noqa: E402
import k250_play as play                # noqa: E402

FAILS = []


def check(name, cond, detail=""):
    print(("  ok    " if cond else "  FAIL  ") + name +
          (f"   [{detail}]" if detail and not cond else ""))
    if not cond:
        FAILS.append(name)


class FakeBox:
    def __init__(self):
        self.sent = []

    async def send(self, obj):
        self.sent.append(obj)

    @property
    def ma_writes(self):
        return [o["MA"] for o in self.sent if "MA" in o]


# --------------------------------------------------------------- the CLI units
def test_cli_speaks_the_box_axis():
    print("\nCLI: `speed N` is the BOX's MA (0..100), converted once, at the edge")

    seen = {}

    def fake_send(cmd, **kw):
        seen["cmd"], seen["kw"] = cmd, kw
        return {"seq": 1}

    real_send, real_wait = control.send, control.wait_ack
    control.send = fake_send
    control.wait_ack = lambda seq, timeout: {"state": "speed", "pid": 1, "seq": seq}
    try:
        rc = control.main(["speed", "80", "--quiet"])
        check("`speed 80` is accepted", rc == 0, f"rc={rc}")
        check("the CLI sends the BOX's MA, not a driver-axis value",
              seen.get("kw", {}).get("box_ma") == 80.0 and
              seen.get("kw", {}).get("ma") is None, str(seen))

        seen.clear()
        rc = control.main(["speed", "0", "--quiet"])
        check("`speed 0` is accepted (slowest, still a value)", rc == 0, f"rc={rc}")
        check("box MA 0 is sent as 0", seen.get("kw", {}).get("box_ma") == 0.0, str(seen))

        seen.clear()
        rc = control.main(["speed", "--auto", "--quiet"])
        check("`speed --auto` releases the lock", rc == 0, f"rc={rc}")
        check("--auto sends the driver's -1 sentinel",
              seen.get("kw", {}).get("ma") == -1.0 and
              seen.get("kw", {}).get("box_ma") is None, str(seen))

        # The whole point: the value that used to saturate the box is REFUSED.
        for bad in ("8000", "101", "-1", "2500"):
            seen.clear()
            rc = control.main(["speed", bad, "--quiet"])
            check(f"`speed {bad}` is REFUSED, not clamped",
                  rc == 2 and not seen, f"rc={rc} seen={seen}")
    finally:
        control.send, control.wait_ack = real_send, real_wait


# ------------------------------------------------------------ the driver side
async def test_driver_mapping():
    print("\ndriver: the axis is inverted, and nothing goes past the apex")
    box = FakeBox()
    pl = play.Player(box, 100.0)
    pl.channels = [0]
    pl.deadline = None
    pl.ma_top = 2500.0

    # THE property that must never flip: the engine's 0 is the box's fastest end.
    await pl.ma(0)
    check("driver 0 (buzziest) -> box MA 100 (fast end)",
          box.ma_writes[-1] == "100", str(box.ma_writes))

    await pl.ma(2500)
    check("driver 2500 (top of the engine axis) -> box MA 0 (SLOW end)",
          box.ma_writes[-1] == "0", str(box.ma_writes))

    await pl.ma(2000)
    check("driver 2000 -> box MA 20 (1/5 back from the fast end)",
          box.ma_writes[-1] == "20", str(box.ma_writes))

    await pl.ma(4000)
    check("driver 4000 (past the apex) clamps to box MA 0, never wraps or errors",
          box.ma_writes[-1] == "0", str(box.ma_writes))

    # and the midpoint is the one place the inversion cannot be seen
    await pl.ma(1250)
    check("the midpoint 1250 of 2500 stays box MA 50 either way",
          box.ma_writes[-1] == "50", str(box.ma_writes))


# ------------------------------------- the conversion follows the DRIVER's apex
async def test_driver_converts_box_ma():
    print("\nthe driver converts box MA with the apex IT was launched with")
    # box -> engine -> back to box must be a round trip, at any apex
    for apex, label in ((2500.0, "the driver's own default"), (2000.0, "run_block's --frequency")):
        box = FakeBox()
        pl = play.Player(box, 100.0)
        pl.channels = [0]
        pl.deadline = None
        pl.ma_top = apex
        await pl._apply_control({"seq": 1, "cmd": "speed", "box_ma": 50}, "speed")
        check(f"box MA 50 -> box write 50 with ma_top {apex:g} ({label})",
              box.ma_writes and box.ma_writes[-1] == "50", str(box.ma_writes))

    # an internal caller can still speak the driver's axis directly
    box = FakeBox()
    pl = play.Player(box, 100.0)
    pl.channels = [0]
    pl.deadline = None
    pl.ma_top = 2000.0
    await pl._apply_control({"seq": 2, "cmd": "speed", "ma": 1000.0}, "speed")
    check("driver-axis 1000 of 2000 is still box MA 50",
          box.ma_writes and box.ma_writes[-1] == "50", str(box.ma_writes))

    # the ends, through the box_ma path, at a non-default apex
    for bx, want in ((0, "0"), (100, "100")):
        box = FakeBox()
        pl = play.Player(box, 100.0)
        pl.channels = [0]
        pl.deadline = None
        pl.ma_top = 2000.0
        await pl._apply_control({"seq": 3, "cmd": "speed", "box_ma": bx}, "speed")
        check(f"box MA {bx} survives the round trip at ma_top 2000",
              box.ma_writes and box.ma_writes[-1] == want, str(box.ma_writes))


# ------------------------------------------------------------------- firmware
def test_v2_only():
    print("\nthe axes are constants now, because there is only one firmware")
    check("the box's MA apex is 100", play.MA_BOX_APEX == 100.0)
    check("the box refuses PA writes", play.PA_WRITABLE is False)
    check("the per-firmware table is gone", not hasattr(play, "FW_AXES"))
    check("the per-firmware helpers are gone",
          not any(hasattr(play, n) for n in
                  ("ma_box_max_for", "pw_scale_for", "pa_writable_for")))
    check("a 2.x major is what this driver accepts",
          play._major("2.00.09--v2.00.09") == "2")
    check("a 1.x box is refused (it must be updated first)", play._major("1.00.05") != "2")
    check("a missing FV is refused too", play._major("") == "")


async def main():
    test_cli_speaks_the_box_axis()
    await test_driver_mapping()
    await test_driver_converts_box_ma()
    test_v2_only()
    print()
    if FAILS:
        print(f"SPEED AXIS: FAIL — {len(FAILS)} check(s): {FAILS}")
        return 1
    print("SPEED AXIS: PASS — all checks")
    return 0


if __name__ == "__main__":
    import asyncio
    raise SystemExit(asyncio.run(main()))
