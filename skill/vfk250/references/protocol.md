# K250-4S protocol reference (measured against real hardware)

BLE device name: `Kx250-4S`. Random/static LE address — it changes on every
power-cycle, so never record or hardcode a MAC; discover by name.

Radio SoC: Nordic nRF52840 (Raytac MDBT50Q module).

## Host → device writes (compact JSON over the write characteristic)

| key | meaning | value |
|---|---|---|
| `PW` | Power, applies to the SELECTED channel (`AC`) | `"0".."100"` — the percent itself (v2). **Verified on the box's LCD 2026-12-01**, fw `2.00.09`: writing **30** shows **30 %** on the box. The dangerous direction is x100 — a 30 % run would then be 0.3 % — so re-check this axis first after any firmware change. (Software cannot check it: read-all does not report `PW`.) |
| `MA` | Multi-Adjust = character axis (direction **unresolved** — see SKILL.md) | `"0".."100"`, apex 100 (v2) |
| `PA` | Pattern slots, array of 4 | e.g. `["Waves","UNPLUG'D","UNPLUG'D","UNPLUG'D"]` — v2 REFUSES writes |
| `AC` | Selected/active channel index | `"0".."3"` — refused for unplugged channels |
| `MP` | Master power cap (box UI `L-05`..`L-100`) | `"5".."100"` — caps every channel regardless of software |
| `CA` | Per-channel status array | `["Active","Unplugged",...]` — request explicitly with `{"CA": ""}` |
| `GP` | Pattern list (dropdown source) | `["Climb","Combo","Intense","Manual","Orgasm","Rhythm","Stroke","Torment","Waves"]` |
| `FV` | Firmware version (read-only) | e.g. `"2.00.09--v2.00.09"` |
| `BC` | Battery % | integer |
| `ER` | Error code | `"0"` normal |

Device → host: notifications echo each accepted write as a one-key JSON object
(`STATE: {"PW": 45}` etc.). A read-all returns the combined state object.

## Output axes (v2 only — getting these wrong fails SILENTLY)

| axis | box range | units |
|---|---|---|
| `PW` | `"0".."100"` | the percent itself |
| `MA` | `"0".."100"` | Multi Adjust — character; direction unresolved |
| `PA` | — | **not writable** (the pattern is set by hand on the box) |

This driver is **v2-only**: it refuses any firmware whose major is not 2, and it
refuses outright when `FV` never arrives. The engine's own speed axis is `0..ma_top`
(2500 by default; whatever the launch passed as `--frequency`), and `ma()` scales it
onto the box's 0..100 **with the apex that launch used** — so an over-range MA clamps,
and character pins at the top while power keeps moving. A caller can send `box_ma`
(the box's own number) and the driver converts; it is the only component that can.

## Channel semantics

- `PW`/`MA` writes apply to the channel currently selected by `AC`. Multi-channel
  driving = alternate `AC` then write, serialized so select+write is atomic.
- The box HOLDS `PW` and `MA` per channel once written (no refresh needed; a
  ~2 s keepalive re-send is harmless insurance). A PATTERN CHANGE (`PA`)
  zeroes that channel's power and frequency.
- A channel with a BLANK pattern slot rejects power writes (echoes `{"PW": 0}`).
- Plug detection: **only `CA` is authoritative.** `PA` slots can read `UNPLUG'D`
  for a channel whose `CA` reads `Active` (verified live). `CA` is not part of
  read-all — request it with `{"CA": ""}` and read it from the reply.
- On v2 the `PA` pattern NAME is unreadable as well: every slot reports `Rhythm`
  whatever is selected on the box (verified 2026-11-20, fw `2.00.09`). `PA` can
  therefore confirm neither plug state nor the chosen pattern — ask the wearer.
- `AC=n` is refused while channel n is unplugged.

## The MA (character) direction is UNRESOLVED — do not assert one

The ENGINE's axis is `0..ma_top` (2500; the launcher passes it as `--frequency`), and
**0 is the buzziest end** while the top is the slow, heavy one. Every pattern docstring,
the wearer's older limits note and his own scene notes ("MA low = smooth and buzzy") agree.

What the BOX's v2 axis does is **not settled**. `hr_modes.py`, `k250_control.py`,
`hr-play.md` and `test_hr_modes` all assert that v2 flipped it — a higher box MA being a
FASTER stroke. Nothing in this repository or in any backup records a measurement: the claim
appeared during the v2 port, and the direction the code has always written is the v1 one
(where MA was a beat PERIOD, so a LOW value was the fast end).

The two answers are not equivalent:

- if v2 did **not** flip, the code is right as it stands;
- if v2 **did** flip, `ma()` must invert what it sends (one line) or all 65 patterns run
  backwards, and `hr_modes`' `mixed` / `reverse` blurbs — the only two that name a MA
  direction — are the ones whose language is wrong.

Settle it on the box, by feel, before writing a direction anywhere: `--pattern map` holds
power flat and steps MA from 0 to the top of the axis in 20 printed steps, so the wearer
can just say which end buzzes. The answer belongs in this section.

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
