#!/usr/bin/env python3
"""The `speed` axis: one unit, one range, one direction.

Two things the v2 docs got wrong at once, and both trip a small model:

  * the CLI advertised the axis as `0..10000` while the driver's own apex is
    `ma_top` = 2500. Everything above 2500 was accepted and then clamped by the
    driver, so `speed 8000` silently pinned the box at its top MA of 100 --
    "I sent 80% and the log says 100".
  * the prose said a higher MA was a SLOWER, heavier beat (the v1 feel, where MA
    was a beat period). On v2 a higher MA is FASTER.

So this guards the contract:
  * the CLI takes the BOX's MA, 0..100, and converts to the driver axis (x25);
  * anything outside that range is REFUSED before a message is written;
  * the driver's own mapping puts box MA 100 exactly on ma_top, and clamps.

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
        check("box MA 80 -> driver axis 2000 (x25)",
              seen.get("kw", {}).get("ma") == 2000.0, str(seen))

        seen.clear()
        rc = control.main(["speed", "0", "--quiet"])
        check("`speed 0` is accepted (slowest, still a value)", rc == 0, f"rc={rc}")
        check("box MA 0 -> driver 0", seen.get("kw", {}).get("ma") == 0.0, str(seen))

        seen.clear()
        rc = control.main(["speed", "--auto", "--quiet"])
        check("`speed --auto` releases the lock", rc == 0, f"rc={rc}")
        check("--auto sends the driver's -1 sentinel",
              seen.get("kw", {}).get("ma") == -1.0, str(seen))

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
    print("\ndriver: box MA 100 sits exactly on ma_top, and nothing goes past it")
    box = FakeBox()
    pl = play.Player(box, 100.0)
    pl.channels = [0]
    pl.deadline = None
    pl.ma_top = 2500.0
    pl.ma_out_max = 100.0            # the box's own v2 apex
    pl.pw_scale = 1.0

    await pl.ma(2500)
    check("driver 2500 -> box MA 100", box.ma_writes[-1] == "100", str(box.ma_writes))

    await pl.ma(2000)
    check("driver 2000 -> box MA 80", box.ma_writes[-1] == "80", str(box.ma_writes))

    await pl.ma(4000)
    check("driver 4000 (past the apex) clamps to 100, never wraps or errors",
          box.ma_writes[-1] == "100", str(box.ma_writes))


# ------------------------------------------------------------------- firmware
def test_v2_only():
    print("\nfirmware table: v2 only, and the v1 axes are gone")
    fv = "2.00.09--v2.00.09"
    check("v2 MA apex is 100", play.ma_box_max_for(fv) == 100.0)
    check("v2 PW scale is x1", play.pw_scale_for(fv) == 1.0)
    check("v2 refuses PA writes", play.pa_writable_for(fv) is False)
    check("the FW_AXES table has no v1 entry", "1" not in play.FW_AXES,
          str(sorted(play.FW_AXES)))
    check("a v1 box is no longer drivable (refused by main)",
          play._major("1.00.05") not in play.FW_AXES)
    check("the fail-safe default IS the v2 axes",
          play.UNKNOWN_AXES == play.FW_AXES["2"], str(play.UNKNOWN_AXES))


async def main():
    test_cli_speaks_the_box_axis()
    await test_driver_mapping()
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
