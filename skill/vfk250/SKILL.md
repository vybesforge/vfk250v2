---
name: vfk250
description: "Use when driving a Kink K250-4S e-stim box over BLE — single or dual channel, with heart-rate monitoring and games."
version: 2.4.3
author: vybesforge
license: Apache-2.0
platforms: [linux, macos, windows]
metadata:
  hermes:
    tags: [k250, e-stim, ble, hardware]
---

# vfk250 — K250-4S control (lean, V2)

## When to Use

Load this skill whenever a Kink K250-4S e-stim box must be driven, stopped, or
status-checked over BLE — scenes, manual blocks, dual-channel work, the vfk250
companion web app, or diagnosing link/ownership/channel state.

Self-contained driver for the Kink K250-4S 4-channel e-stim box over Bluetooth LE.
Engine layer from the k250-forge project (Apache-2.0, see NOTICE). V2 differences:
one driver code path for one or two channels (`k250_play2.py`), ceilings come from
the caller (the wearer's word or the companion web page) instead of a limits file,
and plug detection uses the authoritative `CA` array. The companion GUI lives in
this repo under `web/` and works outside Hermes.

## Setup (once per machine)

```bash
# Linux / macOS
python3 -m venv ~/.vfk250 && ~/.vfk250/bin/pip install bleak
export VK250_PY=~/.vfk250/bin/python     # the driver needs bleak; run_block honours this
```

```powershell
# Windows (PowerShell) -- same venv, different bin dir
py -m venv $HOME\.vfk250
& "$HOME\.vfk250\Scripts\python.exe" -m pip install bleak
$env:VK250_PY = "$HOME\.vfk250\Scripts\python.exe"
```

- **Windows is a supported host.** BLE runs on bleak's WinRT backend (verified against
  a live `Kx250-4S`: discovery, GATT connect, notifications and state reads all work).
  `link_status.py` and `k250_stop.py` reach for PowerShell where Linux uses `/proc` and
  `bluetoothctl`, and the launcher detaches playback with a Windows process group.
  Point `VK250_PY` at the venv's `Scripts\python.exe` — there is no `bin/python`.
- **macOS is a supported host** — verified against hardware, like Windows. It has no
  `/proc` (`link_status.py` falls back to `ps -eo`) and no `bluetoothctl` (it reads the
  `Connected:` group of `system_profiler SPBluetoothDataType`). If it ever reports
  `UNKNOWN`, that probe is the first thing to check.

- Box: powered on, LCD on **Options → Remote App Control** (that is when it advertises).
- Pads: channel 1 only by default, loop complete, seated. Channel 2 only per the dual rules below.
- Never hardcode a MAC: the BLE address is random per power-cycle; discovery is by the name `Kx250-4S`.

## The contract (non-negotiable)

1. Get a CEILING (percent) from the wearer **in this session**. None stated → ask once and do not drive. Pass it as `--cap`. Numbers from old sessions are not permission.
2. Channel 1 is the only channel unless the wearer says channel 2 is wired **and** placed. Current must never cross the heart or chest. No mains, no chest path, ever.
2b. **The box's hardware Maximum Power Level (MP) is the authoritative cap** — have the wearer set it to their true maximum BEFORE any AI-driven scene. Software ceilings and driver clamps are defense in depth, not a guarantee: an AI can make mistakes. (The web stack is tested down to small local models — testing is not a guarantee.)
3. The stop word (default `red`) is absolute: run stop ONCE and verify a fresh zero echo (`STATE: {"PW": 0}` in the log). Unreachable does NOT mean off — have the wearer power the box off physically (hold any knob ~2 s).
4. One BLE client at a time. `link_status.py` reports ownership; BUSY/BLOCKED means an owner exists, never that output is zero. Never start a second driver or reset the adapter while output is uncertain.
5. A failed launch ends the attempt: report once, stop. No retries, no escalation, never raise power to diagnose silence.
6. The launcher returns immediately while playback runs detached. Never wrap it in `timeout` or pipe it to `head`; that kills long scenes early.

## Drive

```bash
python3 scripts/run_block.py --cap CAP --level LVL --secs SECS --pattern tide
```

- Prints one JSON record `{pid, log, state: STARTING_NOT_VERIFIED, ...}` plus a LAUNCHED line. The launcher exiting is NOT the end of playback.
- Read the log once: expect `PLAY <pattern> base=...%`, `PW` echoes while it runs, and at the end fresh `STATE: {"PW": 0}` lines with `all zeroed (ended)`. Only that fresh zero supports a "stopped/zero" claim.
- **The log is compact.** Repeated identical `STATE:` lines collapse to one line plus `(previous repeated xN)`, so a five-minute run is ~200 tokens, not ~12,000. **Read it whole — do not `grep` around it.** A `PW: 0` always appears on a change, which is exactly what confirms a stop. `K250_STATE_RAW=1` restores one line per notification if you ever need the raw stream.
- **Eight patterns are launchable** (the ones with a tuned envelope): `arc`, `compress`, `signature`, `speed_sweep`, `sweep_drop`, `swell`, `tease`, `tide`. The engine ships **66**; the full list is in `references/patterns.md`. To ask at runtime, cheapest first: `scripts/k250_control.py pattern --list`, or read `k250_codec.PATTERN_NAMES` (stdlib-only — the launcher pre-validates against it, so an unknown name is REFUSED before launch).
- **Heart-rate play — FOUR steps, IN THIS ORDER** (why: `references/hr-play.md`):
  1. `run_block.py ...` — the **block FIRST** (its scan needs the adapter's discovery free).
  2. `hr_link.py` — **background it and leave it**; prints `STRAP LINKED` and holds the link
     (`--check` reports it any time; REFUSES if no block is running).
  3. `hr_drive.py --trace F --feed-only` — **background it too**; attaches by address. It can take
     ~40 s to attach: a quiet first half-minute is NORMAL — do NOT kill it.
  4. `hr_modes.py <mode> --cap N --secs S` — the game, in the FOREGROUND. Modes: `mirror punish
     earned gate cooldown mixed reverse` + `tour`. Bands are a % of his measured HR; `--cap`/`--secs`
     required; the log's `effective:` line gives the REAL bands (the blurb's numbers are defaults).
  - Steps 2 and 3 MUST be background jobs — never foreground them with a timeout (the feed exits,
    the trace goes stale, and the mode aborts `no fresh HR to calibrate`). Use the tool's background
    flag, never `nohup`/`&`.
  - Radio scripts need a python WITH bleak (`~/.vfk250/bin/python`, or `VK250_PY`): `run_block`
    self-picks, `hr_drive` refuses clearly without it. Stale HR holds LOW, never escalates. The
    watch sleeps — re-arm Broadcast HR, then `hr_link` again.
  - **Never write your own scan/connect script.** Use `hr_link.py` / `hr_drive.py`. A hand-rolled
    connect loses the BlueZ race and burns minutes; if the link won't come up, run
    `hr_link.py --check` and act on what it says. Do not improvise around it.
  - **A held link OUTLIVES the session that started it.** `hr_link` holds discovery forever, so one
    left running when a session ends OWNS the adapter, and every later connect fails
    `InProgress` / `device not found` with nothing to point at. `hr_link.py --check` names a stray
    holder; `--release` clears it. **Run `--check` FIRST whenever the strap won't connect.**
  - **Never power-cycle the radio during a scene** (`bluetoothctl power off/on`) — it drops the BOX
    link and kills the run. That is recovery for a wedged adapter while nothing is playing.
- Optional envelope: `--base B --peak P` override the flat `--level` (both ≤ cap; the JSON record echoes level, base and peak).
- Bounds enforced in launcher AND driver: `0 < level <= cap <= 100`, `1 <= secs <= 3600`.

## Dual channel (V2)

Same launcher, add the ch2 fields — `k250_play2.py` is the single code path for one or two channels:

```bash
python3 scripts/run_block.py --cap 50 --level 30 --secs 300 --pattern swell \
                             --cap2 25 --level2 12 --pattern2 tide
```

- Each channel gets its OWN waveform frame (pattern/base/peak) and its OWN ceiling; ch2 never inherits ch1's numbers. AC-select + PW/MA writes are atomic under one lock, so a value can never land on the wrong channel.
- Preconditions (the driver verifies and REFUSES both channels rather than degrading silently):
  - ch2 must read **Active** in `CA` (pads plugged).
  - Each driven channel's pattern slot must be set to **Manual by hand on the box**: v2 firmware refuses pattern (PA) writes over BLE; a blank slot rejects power (echoes `PW: 0`); a patterned slot runs the box's own generator on top of yours.
- Start low (≈10%) on a freshly wired channel and verify per-channel echoes in the log before raising anything.

## Zero (between beats) vs Stop (end the session)

These are different acts and must not share a button. Zero drops him to nothing
and keeps the scene; stop ends the run.

```bash
"$VK250_PY" scripts/k250_control.py zero        # power to 0, LINK HELD, session alive
"$VK250_PY" scripts/k250_control.py resume      # back to the pattern's own level
"$VK250_PY" scripts/k250_control.py level 34    # move the level LIVE, no restart
"$VK250_PY" scripts/k250_control.py level 45 --channel 2
"$VK250_PY" scripts/k250_control.py speed 80    # lock CHARACTER (box MA 0..100); higher = FASTER
"$VK250_PY" scripts/k250_control.py speed --auto  # release it back to the wave
"$VK250_PY" scripts/k250_control.py pattern tease # swap the DRIVER'S wave mid-run
"$VK250_PY" scripts/k250_control.py pattern --list
"$VK250_PY" scripts/k250_control.py kill        # zero AND end the run
"$VK250_PY" scripts/k250_control.py status      # read the last ack; no BLE, no box
```

`k250-zero` / `k250-resume` / `k250-level` / `k250-speed` / `k250-pattern` in `scripts/`
are the same for a human's fingers.

**`level` vs `speed` vs `pattern` — three different axes, do not mix them up:**

| command | axis | what it changes |
|---|---|---|
| `level N` | POWER | where the wave sits; the shape moves, it is not flattened |
| `speed N` | MA / character, box **0..100** | a HIGHER MA = a FASTER, tighter stroke; **locked**, so a sweeping wave cannot undo it |
| `pattern NAME` | the wave itself | the driver's OWN waveform — **not** the box's `PA` slot |

**`pattern` is not the box's pattern.** On v2 firmware the box refuses pattern (`PA`)
writes over BLE entirely: its own slot is set BY HAND on the device and no software
here changes it. What `pattern` swaps is the driver's local waveform — the stream of
`PW` values it sends. That one is ours, and it is swappable live. The session's clock
does not reset on a swap: he gets the new wave for the time remaining, and the run
keeps its deadline, ceiling and link. An unknown name is acked `pattern-refused` —
never silently ignored, never faked.

**How it works.** The box has ONE BLE link and the running driver owns it, so a
mid-scene change cannot be a second BLE client. The command is a *message*:
`k250_control.py` writes `control.json` in the runtime dir, the driver's
`watch_control()` task reads it and acts, and the driver writes an **ack tied to
the seq that asked** so the caller can tell "the driver did it" from "nobody was
listening".

- `zero` writes `PW=0` on **every live channel**, not just the selected one, and
  sets `paused`; the run keeps its link, its deadline and `stop=False`.
  `w()`/`w_ch()` clamp to 0 while paused, so *every* pattern obeys without any
  pattern knowing about pause. Zero writes still go through, so the tick doubles
  as a keepalive at zero.
- `resume` clears `paused` AND the power-write cache — otherwise the cache would
  see the level as "unchanged" and he would stay at zero.
- **Exit 2 = NO DRIVER ANSWERED**: nothing was sent to the box, power is
  unchanged. That is not a zero and must never be reported as one. To get power
  to zero with no driver running, that is `k250-stop` — it connects and kills.
- A `zero` only reaches a driver that was started **after** this landed; a
  driver already in memory keeps running its own code. If in doubt, `status`.

## Stop — the session ender

```bash
"$VK250_PY" scripts/k250_stop.py
```

- Kills any running `k250_play*` driver, then zeroes every plugged channel and prints a `STOPPED:` line naming the channels it wrote.
- Exit 1 / no zero echo = UNCONFIRMED → physical power-off (hold a knob ~2 s). Never SIGKILL a driver yourself: the box holds its last power with no dead-man switch.
- **Link drop mid-run**: `k250_play2.py` catches the dead link during shutdown, makes ONE fresh reconnect attempt to zero every driven channel, and exits **4 = ZEROING UNCONFIRMED** if that also fails (the log then carries the physical power-off instruction). Treat exit 4 as an unconfirmed stop, never as success.
- A kill cannot be undone by `resume` — the driver is gone. That is the point.

## Status / ownership (read-only; never touches BLE)

```bash
python3 scripts/link_status.py
```

IDLE → safe to launch (or make one direct probe). BUSY/CONFLICT → report the existing owner and do nothing. A stale cache is not live evidence; a link is not proof of output.

## Firmware & protocol traps

- **v2 firmware only.** PW is the percent itself (×1) — verified on the box's LCD 2026-12-01 (writing 30 shows 30 %) — MA apexes at 100 with the direction still unresolved (below), PA writes are refused (the pattern is set by hand on the box). Any non-2.x major → the driver refuses, as does a missing `FV`. Details: `references/protocol.md`.
- Plug status is **CA**, which must be requested explicitly (`{"CA": ""}`) — it is not in read-all. **PA slots lie**: verified live `CA=['Active','Active',...]` while `PA=['Rhythm',"UNPLUG'D",...]`.
- **On v2 firmware the `PA` pattern NAME is unreadable too.** Every slot reports `Rhythm` no matter which pattern is actually selected on the box — verified 2026-11-20 on fw `2.00.09` (box set to another pattern by hand, `PA[0]` still `Rhythm`). So `PA` can confirm neither plug state nor the chosen pattern. Never treat a `Rhythm` reading as "the box is on Rhythm", and never use it to verify the wearer's selection — ask them.
- **The MA (character) axis — one open question, and it must not be guessed.**
  The ENGINE's axis is `0..ma_top` (2500, and capped by the wearer's `limits.json`),
  and **0 is the buzziest end** while the top is the slow, heavy one. Every pattern
  docstring, the wearer's own `limits.json` note and his scene notes all agree on that.
  What the BOX's v2 axis does is **unresolved**: `hr_modes.py`, `k250_control.py`,
  `hr-play.md` and `test_hr_modes` assert that v2 flipped it (higher = faster), but
  nothing in this tree or in the backups records a measurement — the claim appeared
  during the v2 port, and the direction the code has always written is the v1 one. If
  v2 really did flip, `ma()` has to invert what it sends or all 65 patterns run
  backwards (one line, in `ma()`). **Settle it by feel before writing a direction
  anywhere:** `--pattern map` steps MA from 0 to the top of the axis and prints each
  step, so the wearer can just say which end buzzes.
- `MP` is the box's own master cap (L-05..L-100) and limits every channel regardless of software. Ask the wearer what it is set to; don't assume.
- BlueZ wedge after a crashed scan (`org.bluez.Error.InProgress`): full `bluetoothctl power off && bluetoothctl power on` cycle; the HCI number can re-enumerate.
- **Windows**: there is no BlueZ to wedge. Ownership comes from the CIM process list, and "is the box connected" from `Get-PnpDevice -PresentOnly -Class Bluetooth` — a Bluetooth PnP node exists only while the peripheral is CONNECTED, so that listing is the live-link signal (the host's own controllers/enumerators are present too and never match `Kx250`). A non-paired Web Bluetooth link is invisible to it. `k250_play2.py` installs its SIGINT/SIGTERM handlers via `signal.signal` (asyncio's `add_signal_handler` is unsupported on Windows), and `k250_stop.py` terminates pattern processes — `TerminateProcess` runs no exit handler, which is why the `PW=0` writes that follow it are the ones that matter.

## Companion web app

`web/` — FastAPI bridge + single-page UI for use outside Hermes: chat personas that drive the box via `[[stim]]` tags, per-channel ceiling sliders (the page is the ceiling authority), a queue that never stacks commands blindly, and optional portrait generation. See `web/README.md`.
