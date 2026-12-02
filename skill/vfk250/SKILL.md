---
name: vfk250
description: "Use when driving a Kink K250-4S e-stim box over BLE — single or dual channel, with heart-rate monitoring and games."
version: 3.1.0
author: vybesforge
license: Apache-2.0
platforms: [linux, macos, windows]
metadata:
  hermes:
    tags: [k250, e-stim, ble, hardware]
---

# vfk250 — drive a Kink K250-4S

Self-contained BLE driver. One or two channels. Ceiling comes from the wearer
this session (no limits file). Companion web app is a separate repo:
https://github.com/vybesforge/vfk250-web — this skill does not need it.

## Safety (read first)

1. Ask the wearer for a ceiling (percent) **this session**. No number → ask once, do not drive. Pass it as `--cap`. Old sessions are not permission.
2. Channel 1 only, unless the wearer says channel 2 is wired **and** placed. Current must never cross the heart or chest. No mains, no chest path.
3. Have the wearer set the box's hardware Maximum Power Level (`MP`, L-05..L-100) to their true maximum **before** any scene. Software caps are a backup, not a guarantee.
4. Stop word (default `red`) is absolute. Run **stop once**, then confirm a fresh `STATE: {"PW": 0}` in the log. If the box is unreachable it is **not off** — have the wearer hold any knob ~2 s.
5. One BLE client at a time. If `link_status.py` is not `IDLE`, report the owner and stop. Never start a second driver. Never power-cycle the adapter while output is uncertain.
6. A failed launch ends the attempt: report once. No retries, no escalation, never raise power to diagnose silence.
7. The launcher exits immediately; playback keeps running. Do not wrap it in `timeout` or pipe it to `head`.
8. `zero` is not stop. `zero` writes PW=0 and keeps the scene. `kill` / `k250_stop.py` ends the run.
9. A heart-rate game and a pattern never run together. HR play needs `--pattern flat`; anything else is refused.

## Setup (once per machine)

```bash
python3 -m venv ~/.vfk250 && ~/.vfk250/bin/pip install bleak
export VK250_PY=~/.vfk250/bin/python
```

Windows: use `$HOME\.vfk250\Scripts\python.exe` and set `$env:VK250_PY` to that path.

Box: on, LCD at **Options → Remote App Control**. Pads seated on channel 1.
Never hardcode a MAC — the address changes every power-cycle; look for `Kx250-4S`.

On Linux, `run_block.py` power-cycles the Bluetooth adapter three times **before
launch** (a BlueZ wedge otherwise makes the next scan fail). Do not cycle it
yourself, and never cycle mid-scene — that would drop the box. Details:
`references/protocol.md`.

## 1. Check the link (read-only)

```bash
python3 scripts/link_status.py
```

`IDLE` → safe to launch. Anything else → report the owner, do nothing.

## 2. Drive a block

```bash
python3 scripts/run_block.py --cap 50 --level 30 --secs 300 --pattern tide
```

Launchable patterns: `arc`, `compress`, `signature`, `speed_sweep`, `sweep_drop`, `swell`, `tease`, `tide`. Full list: `references/patterns.md` or `scripts/k250_control.py pattern --list`.

The command prints a JSON record and `LAUNCHED`, then exits. That is not the end of playback. Read the log it names, whole (do not grep): look for `PLAY ...`, live `PW` echoes, and at the end a fresh `STATE: {"PW": 0}` with `all zeroed (ended)`. Only that fresh zero means it stopped.

Bounds: `0 < level <= cap <= 100`, `1 <= secs <= 3600`. Optional envelope: `--base B --peak P` (both ≤ cap).

## 3. Change a running block

These are messages to the running driver (it owns the only BLE link). Use
`scripts/k250_control.py` or the `k250` front door. **Exit 2 = NO DRIVER ANSWERED**:
nothing was sent, power is unchanged. Do not call that a zero. With no driver, use `k250_stop.py`.

| Goal | Command |
|---|---|
| Silence, keep the scene | `"$VK250_PY" scripts/k250_control.py zero` |
| Bring power back, or move it | `"$VK250_PY" scripts/k250_control.py level 34` |
| Channel 2 level | `"$VK250_PY" scripts/k250_control.py level 20 --channel 2` |
| Lock character (MA 0=slow, 100=fast) | `"$VK250_PY" scripts/k250_control.py speed 80` |
| Hand character back to the wave | `"$VK250_PY" scripts/k250_control.py speed --auto` |
| Swap the driver's wave (not the box Pattern) | `"$VK250_PY" scripts/k250_control.py pattern tease` |
| End the run | `"$VK250_PY" scripts/k250_control.py kill` |
| Read the last ack (no BLE) | `"$VK250_PY" scripts/k250_control.py status` |

After `zero`, pattern ticks stay at PW=0 until a person runs `level N` or `pattern NAME` (an HR game's level cannot lift it). There is no `resume`. `zero --channel N` targets one channel; default is every live channel.

Do not mix the axes: `level` is power, `speed` is character, `pattern` is which driver wave is running.

## 4. Stop (end the session)

```bash
"$VK250_PY" scripts/k250_stop.py
```

Kills any `k250_play*` driver, writes PW=0 on every plugged channel, and prints `STOPPED:` only when the **box reports** PW=0. Exit 1 or a driver exit 4 = UNCONFIRMED → physical power-off (hold a knob ~2 s). Never SIGKILL a driver yourself.

## Dual channel

Same launcher; add ch2 fields. Each channel has its own pattern, level, and `--cap` / `--cap2`.

```bash
python3 scripts/run_block.py --cap 50 --level 30 --secs 300 --pattern swell \
                             --cap2 25 --level2 12 --pattern2 tide
```

The driver refuses both channels if ch2 is not **Active** in `CA`. Set each driven channel's box **Pattern** by hand to **Stroke** (`Intense` as fallback). Never Manual. A blank slot rejects power (`PW: 0`). Start low (~10%) on a newly wired channel.

## Heart-rate play

Four steps, in this order: `run_block --pattern flat` → `hr_link` → `hr_drive --feed-only` → `hr_modes`.
The block **must** be `flat`: a game sets power and speed itself and cannot share with a pattern. A non-flat block, or a second game, is refused (exit 3) with the reason. While a game runs, `pattern X` (X not flat) is refused too. To get a pattern back: end the game first.
Run steps 2–3 in the background. Do not write your own scan or connect. Full procedure: `references/hr-play.md`. Tuning: `references/hr-tuning.md`.

## Firmware and axes

Firmware **2.x only** (refuses anything else, and refuses if `FV` never arrives). Updater: https://www.kinkstore.com/estim/firmware/

`PW` and `MA` are the box's own 0..100, sent as written. `PW` 0 = off, 100 = peak. `MA` 0 = slowest, 100 = fastest. Protocol traps (Pattern vs Pulse Adjust, `CA` for plug state): `references/protocol.md`.
