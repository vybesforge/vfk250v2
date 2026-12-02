# K250-4S protocol reference (measured against real hardware)

BLE device name: `Kx250-4S`. Random/static LE address — it changes on every
power-cycle, so never record or hardcode a MAC; discover by name.

Radio SoC: Nordic nRF52840 (Raytac MDBT50Q module).

## Host → device writes (compact JSON over the write characteristic)

| key | meaning | value |
|---|---|---|
| `PW` | Power, applies to the SELECTED channel (`AC`) | `"0".."100"` — the percent itself. **Verified on the box's LCD 2026-12-01**, fw `2.00.09`: writing **30** shows **30 %** on the box. The dangerous direction is x100 — a 30 % run would then be 0.3 % — so re-check this axis first after any firmware change. (Software cannot check it: read-all does not report `PW`.) |
| `MA` | Multi-Adjust = character axis — **`0` SLOW, `100` FAST** (settled on the box 2026-12-01) | `"0".."100"`, apex 100 |
| `PA` | The box's **Pattern** slots, array of 4 — see the naming note below: the wire calls it `PA`, the BOX calls it **Pattern**, and it is NOT Pulse Adjust | e.g. `["Waves","UNPLUG'D",...]` — writes are refused, and the value is junk (below) |
| `AC` | Selected/active channel index | `"0".."3"` — refused for unplugged channels |
| `MP` | Master power cap (box UI `L-05`..`L-100`) | `"5".."100"` — caps every channel regardless of software |
| `CA` | Per-channel status array | `["Active","Unplugged",...]` — request explicitly with `{"CA": ""}` |
| `GP` | Pattern list (dropdown source) | live 2026-12-01: `["Climb","Stroke","Waves","Combo","Orgasm","Sine","Intense","Torment","Manual"]` — **read it, never assume it**: the list changed with firmware 2.0 (Sine arrived, Rhythm went) |
| `FV` | Firmware version (read-only) | e.g. `"2.00.09--v2.00.09"` |
| `BC` | Battery % | integer |
| `ER` | Error code | `"0"` normal |

Device → host: notifications echo each accepted write as a one-key JSON object
(`STATE: {"PW": 45}` etc.). A read-all returns the combined state object.

## Output axes (getting these wrong fails SILENTLY)

| axis | box range | units |
|---|---|---|
| `PW` | `"0".."100"` | the percent itself |
| `MA` | `"0".."100"` | Multi Adjust — character; box `0` = SLOW, `100` = FAST |
| `PA` | — | **not writable** (the pattern is set by hand on the box) |

This driver is **2.x only**: it refuses any firmware whose major is not 2, and it
refuses outright when `FV` never arrives. There is ONE speed axis and it is the box's own:
`0..100`, `0` slow, `100` fast, sent as the number written. A value over the top clamps and
character pins there while power keeps moving -- so a pattern that asks for `2500` just sits at
the top, silently. That is the one failure this shape allows, which is why
`tests/test_speed_axis.py` scans the engine for an over-scale literal.

## The control channel — mid-scene changes without a second BLE client

The box has ONE BLE link and the running driver owns it, so a mid-scene change (`zero`,
`resume`, `level`, `speed`, `pattern`, `kill`) cannot be another client. It is a *message*:
`k250_control.py` writes `control.json` in the runtime dir, the driver's `watch_control()`
task reads it and acts, and the driver writes an **ack tied to the seq that asked**, so a
caller can tell "the driver did it" from "nobody was listening". (The box also echoes the
sequence number at u16LE offset 3 of the decoded frame — nothing here needs that, but it is
why the field exists.)

- `zero` writes `PW=0` on **every live channel**, not just the selected one, and sets
  `paused`; the run keeps its link, its deadline and `stop=False`. `w()`/`w_ch()` clamp to 0
  while paused, so every pattern obeys without any pattern knowing about pause. Zero writes
  still go through, so the tick doubles as a keepalive at zero.
- `resume` clears `paused` AND the power-write cache — otherwise the cache would read the
  level as "unchanged" and he would stay at zero.
- `k250_control.py status` reads the last ack with no BLE at all.
- One message slot: `control.json` holds a single message, so posting `level` then `speed`
  back to back means the second clobbers the first. Wait for each ack.

## Channel semantics

- `PW`/`MA` writes apply to the channel currently selected by `AC`. Multi-channel
  driving = alternate `AC` then write, serialized so select+write is atomic.
- The box HOLDS `PW` and `MA` per channel once written (no refresh needed; a
  ~2 s keepalive re-send is harmless insurance). A PATTERN CHANGE (`PA`)
  zeroes that channel's power and frequency.
- A channel with a BLANK pattern slot rejects power writes (echoes `{"PW": 0}`).
- Plug detection: **only `CA` is authoritative.** `PA` reads `UNPLUG'D` for channels whose
  `CA` reads `Active`, and every `PA` slot reports `Rhythm` whatever is selected on the box.
  So `PA` confirms neither plug state nor the chosen pattern — ask the wearer. `CA` is not
  part of read-all: request it with `{"CA": ""}` and read it from the reply.
- `AC=n` is refused while channel n is unplugged.

## The MA axis — one axis, the box's: `0` SLOW, `100` FAST

Settled on the box 2026-12-01 (fw `2.00.09`), by the wearer at flat power: MA 0 is the slow
end, MA 100 is the fast one. The same session had walked the axis by echo (25 / 50 / 75 / 100)
and he named the feel at each step.

**There is no second axis and no conversion.** `PW` and `MA` are both the box's own `0..100`,
and both are sent as the number written. For a while this project carried a `0..2500`
"engine" axis that ran *0 = buzziest* — the opposite end from the box — so `ma()` had to
invert every value on the way out to keep the patterns' gestures honest. That axis is gone:
patterns now author `0..100` in the box's own direction, which deleted the scaling, the
`--frequency` apex and the inversion together.

What that costs: nothing is left to get wrong silently, but a false step in the *other*
direction is now impossible to catch in software — nothing rescales, so a pattern that asks
for `2500` just clamps to the top and sits there. `tests/test_speed_axis.py` therefore asserts
that no numeric literal in any MA call is over the axis, which is exactly how the old axis
would try to come back.

`k250_control.py speed N` sends the same number, and the ack echoes it back
(`SPEED -> 50 locked`).

### Three names that collide: Pattern, Multi Adjust, Pulse Adjust

The box's panel and the wire do not use the same words for the same things.

| on the BOX | on the wire | range | what it is |
|---|---|---|---|
| **Pattern** — Rhythm, Stroke, Manual, Climb, ... | `PA` (array of 4 names) | — | which of the BOX's own waveforms runs |
| **Multi Adjust** | `MA` | `"0".."100"` | the character / frequency dial |
| **Pulse Adjust** | *not mapped* | `-100 ... 0 ... +100` | a second character dial |
| Power | `PW` | `"0".."100"` | the level |

So the wire key `PA` is the box's **Pattern**, while the box's **PA** is **Pulse Adjust**. Read
the column, not the letters — the collision is the firmware's, not ours.

Practically:

- the box's **Pattern** cannot be read over BLE and cannot be written: it is set by hand on
  the box. `PA` reports a CONSTANT placeholder for a live slot — and the name it reports,
  `Rhythm`, **is not even in the firmware's own `GP` list any more** (it is `Sine` now). So
  it is not a read of your selection; it is a leftover string in the firmware.
- **Pulse Adjust** is not reachable over BLE at all today. It does not appear in a read-all,
  and no known key carries it.

**Open question:** the write refusal above was established for ARRAY writes to `PA`. Whether a
SCALAR write — to `PA` or to some other key — reaches Pulse Adjust has never been tried. If one
lands, that is a third axis the driver does not use at all. Test it deliberately: wearer wired,
a spoken ceiling, low power.

## Connection lifecycle notes

- The box advertises only while awake with the LCD on (Options → Remote App
  Control). A sleeping box is invisible: not connected ≠ off.
- After connecting, subscribe to notifications, send read-all, and WAIT for the
  `FV` field before trusting any axis (early partial replies can be empty).
  Re-ask every ~3 s for up to ~12 s before declaring a read timeout.
- One BLE client at a time. Two concurrent drivers corrupt each other's channel
  selection. Ownership must be checked before connecting (see link_status).
- Host support: Linux (BlueZ), Windows (WinRT through bleak) and macOS — all three
  verified against hardware. `link_status.py` answers the same two questions on
  each: running driver processes (/proc, the CIM process list, or `ps -eo`) and
  whether the box is connected (`bluetoothctl devices Connected`,
  `Get-PnpDevice -PresentOnly -Class Bluetooth`, or the `Connected:` group of
  `system_profiler SPBluetoothDataType`). On Windows a Bluetooth PnP node exists
  only while the peripheral is CONNECTED, so that listing is the live-link signal;
  a non-paired Web Bluetooth link is invisible to it.
- Windows-only detail worth having: `k250_play2.py` installs its SIGINT/SIGTERM handlers
  through `signal.signal` (asyncio's `add_signal_handler` is unsupported there), and
  `k250_stop.py` terminates pattern processes with `TerminateProcess` — which runs no exit
  handler at all, so the explicit `PW=0` writes that follow it are the ones that matter.
