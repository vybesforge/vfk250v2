# vfk250

**Drive the Kink K250-4S e-stim box from an AI agent or a browser** — single or
dual channel, with hard safety rails.

Two halves, two repos:

| | what | who it's for |
|---|---|---|
| [`skill/vfk250/`](skill/vfk250/) | A [Hermes Agent](https://hermes-agent.nousresearch.com/docs) skill: lean V2 driver manual + self-contained scripts | any Hermes profile — drop it in the skills directory and the agent can drive the box |
| [vfk250-web](https://github.com/vybesforge/vfk250-web) | Companion web app (**separate repo**): FastAPI bridge + single-page UI (chat personas, per-channel ceilings, stim queue, portrait generation) | anyone — runs standalone, no Hermes required |

The engine layer (BLE client, codec, 65-pattern waveform engine, stop) comes
from [k250-forge](https://github.com/vybesforge/k250-forge) (Apache-2.0, see
[NOTICE](NOTICE)). V2 adds:

- **One driver, one or two channels** — `k250_play2.py` gives every channel its
  own waveform frame and ceiling; AC-select + power writes are atomic under one
  lock, so a value can never land on the wrong channel.
- **Caller ceilings** — the cap comes from the wearer's word this session (or
  the web page's sliders), enforced in both the launcher and the driver. No
  limits file to drift.
- **Honest channel detection** — plug status is read from the box's `CA` array
  (the `PA` pattern slots lie about it; see the protocol reference).
- **Fail-closed everywhere** — unknown firmware, unplugged requested channel,
  busy link, bad arguments: refuse, report once, never retry, never degrade
  silently.
- **Host-portable** — Linux (BlueZ), Windows (WinRT) and macOS. The ownership
  check and the stop use whichever the host offers (`/proc` + `bluetoothctl`,
  the CIM process list + the present Bluetooth PnP tree, or `ps -eo` +
  `system_profiler`); the driver itself is one code path everywhere.
- **Loopback by default** — the web bridge listens on `127.0.0.1` and gates
  state-changing requests on `Origin`; exposing it past loopback is deliberate
  and, being unauthenticated, yours to protect. A stop is CONFIRMED only when the
  box echoes `PW=0`, and a driver that can't confirm zero exits with an
  unconfirmed-zero code rather than claiming success.

## The safety contract (both halves)

1. A ceiling is obtained from the wearer **per session**; nothing drives without one.
2. Channel 1 only unless the wearer says channel 2 is wired and placed. **Current never crosses the heart or chest.**
3. The stop word (default `red`) is absolute: stop once, verify a fresh zero echo (`STATE: {"PW": 0}` in the log); if the box is unreachable it is NOT off — power it off physically (hold any knob ~2 s).
4. One BLE client at a time; a busy link is reported, never competed with.
5. A failed attempt is reported once. No retries, no escalation, never raise power to diagnose silence.

## Quick start

```bash
# driver environment (bleak)
python3 -m venv ~/.vfk250 && ~/.vfk250/bin/pip install bleak
export VK250_PY=~/.vfk250/bin/python

# read-only ownership/link check (never touches BLE unless IDLE)
python3 skill/vfk250/scripts/link_status.py

# one bounded block: 30% for 5 minutes, ceiling 50
python3 skill/vfk250/scripts/run_block.py --cap 50 --level 30 --secs 300 --pattern tide

# one bounded block with a power envelope: 10% floor, 25% peak
python3 skill/vfk250/scripts/run_block.py --cap 50 --level 25 --base 10 --peak 25 --secs 300 --pattern swell

# stop (kills drivers, zeroes every plugged channel, prints confirmation)
"$VK250_PY" skill/vfk250/scripts/k250_stop.py
```

On Windows the driver venv lives under `Scripts\` instead of `bin/`:

```powershell
py -m venv $HOME\.vfk250
& "$HOME\.vfk250\Scripts\python.exe" -m pip install bleak
$env:VK250_PY = "$HOME\.vfk250\Scripts\python.exe"
```

Full operating manual: [`skill/vfk250/SKILL.md`](skill/vfk250/SKILL.md).
Before publishing any change: [`docs/ON-THE-BOX.md`](docs/ON-THE-BOX.md) — the hardware gate the unit tests cannot cover.
Testing 3.x end to end: run the suite (`for t in tests/test_*.py; do python3 "$t" || echo FAIL $t; done`)
and then `docs/ON-THE-BOX.md`, which is the gate. Nothing here drives the radio.
Protocol details and firmware traps: [`skill/vfk250/references/protocol.md`](skill/vfk250/references/protocol.md).
Web app (separate repo): [vfk250-web](https://github.com/vybesforge/vfk250-web).

## Hardware

[Kink K250-4S](https://kinkstore.com) 4-channel e-stim power box, firmware
firmware **2.x only**. Support for 1.x is gone and the driver refuses any other major —
and the box ships with v1.08, so update it first: https://www.kinkstore.com/estim/firmware/ BLE name `Kx250-4S`. Hosts: Linux (BlueZ), Windows
(WinRT) and macOS —
all verified against real hardware. Nothing here is medical advice; the wearer
owns every limit.

## License

Apache-2.0 — see [LICENSE](LICENSE) and [NOTICE](NOTICE).
