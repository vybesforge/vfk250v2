#!/usr/bin/env python3
"""hr_link — put the HR strap (Garmin watch on Broadcast HR) on the box's adapter.

TWO HARD-WON FACTS, encoded so nobody has to rediscover them:

1. BlueZ DELETES a non-bonded device the instant discovery stops. So the obvious
   "scan, then connect" loses a race with that deletion and fails
   `device 'dev_..' not found` — with the occasional lucky success that makes it
   look flaky rather than wrong. Hold discovery ON and connect while it is
   running, and a Garmin accepts. Stop discovery afterwards and the link drops
   again, so this keeps a `bluetoothctl` session alive to hold both.

2. The adapter's discovery must be FREE when the BOX connects — the block's own
   scan needs it. So the order is BLOCK FIRST, strap second. Enforced below,
   because getting it backwards costs a whole debugging session.

Run it in the background; it prints STRAP LINKED once the watch is up, then holds
the link (and reconnects if the watch sleeps). `hr_drive.py` then attaches by
address — it does not need a scan of its own.

Usage:  hr_link.py            link + hold
        hr_link.py --check    report the link state and exit (safe to run anytime)
"""
from __future__ import annotations

import os
import subprocess
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from hr_drive import resolve_addr   # the MAC pin: $K250_HR_ADDR or ~/.config/k250/hr-watch.addr

# Processes that own the BOX link. Mirrors link_status.DRIVERS; hr_drive is absent
# on purpose (it holds the strap, never the box).
BOX_DRIVERS = ("k250_play2.py", "k250_play.py", "k250_stim_play.py", "k250_ctl.py")
RETRY_EVERY = float(os.environ.get("K250_HR_RETRY", "8"))
LINK_WAIT = float(os.environ.get("K250_HR_LINK_WAIT", "90"))
REASON = ("On the watch: Settings -> Sensors & Accessories -> Broadcast Heart Rate -> Start, "
          "screen awake. Phone Bluetooth OFF. The broadcast sleeps after a few minutes.")


def box_running() -> bool:
    """Is a box driver up? (If we can't tell, don't block the operator.)"""
    try:
        out = subprocess.run(["ps", "-eo", "cmd"], capture_output=True, text=True,
                             timeout=10).stdout
    except Exception:
        return True
    return any(d in out for d in BOX_DRIVERS)


def connected(addr: str) -> bool:
    try:
        out = subprocess.run(["bluetoothctl", "info", addr], capture_output=True,
                             text=True, timeout=10).stdout
    except Exception:
        return False
    return "Connected: yes" in out


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    addr = resolve_addr()

    if "--check" in argv or "-c" in argv:
        print(f"strap {addr[-5:]}: " + ("LINKED" if connected(addr) else "not linked"))
        return 0

    if not box_running():
        print("REFUSED: start the block FIRST (run_block.py ...). Linking the strap turns the "
              "adapter's discovery ON and the block's own scan needs it free — in that order "
              "neither steals the other's link. Reverse it and one of them fails.", flush=True)
        return 3
    if connected(addr):
        print(f"STRAP LINKED already ({addr[-5:]}) — nothing to do", flush=True)
        return 0

    print(f"linking strap {addr[-5:]} — holding discovery ON (the bit that matters) ...",
          flush=True)
    bt = subprocess.Popen(["bluetoothctl"], stdin=subprocess.PIPE,
                          stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, text=True)

    def say(line: str) -> None:
        if bt.stdin:
            bt.stdin.write(line + "\n")
            bt.stdin.flush()

    say("agent on")
    say("scan on")
    t0 = time.time()
    linked = False
    while True:
        say(f"connect {addr}")
        for _ in range(max(1, int(RETRY_EVERY))):
            time.sleep(1)
            if connected(addr):
                linked = True
                break
            if time.time() - t0 > LINK_WAIT:
                say("scan off")
                bt.terminate()
                print(f"REFUSED: no strap link after {LINK_WAIT:.0f}s. {REASON}", flush=True)
                return 4
        if linked:
            break

    print(f"STRAP LINKED ({addr[-5:]}) — holding the session so the link stays up", flush=True)
    while True:                      # hold discovery; watch for the broadcast sleeping
        time.sleep(5)
        if not connected(addr):
            print("strap dropped — reconnecting. If it keeps happening, re-arm Broadcast HR; "
                  + REASON, flush=True)
            say(f"connect {addr}")


if __name__ == "__main__":
    sys.exit(main())
