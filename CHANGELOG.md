# Changelog

## 2.1.0 — the mid-scene control channel

Before this release the driver had exactly one way to drop power: **stop**, which
killed the run. That is the right shape for *end this* and completely wrong for the
beat between two beats, where the whole point is to drop power to zero and bring it
back **without** tearing down the link and the session. One button was doing two
jobs, and the wrong one was winning.

The box has exactly **one** BLE link, and during a scene the running driver owns it.
So a mid-scene change cannot be a second BLE client — it has to be a *message* to the
process that already holds the link. That is what `k250_control.py` is.

### Added

- **`k250_control.py`** — the control channel. Writes a command to `control.json` in
  the runtime dir; the driver's `watch_control()` task reads it, acts, and writes an
  **ack tied to the seq that asked**. That tie is the point: it makes *"the driver did
  it"* distinguishable from *"nobody was listening"*, which are very different claims
  and only one of them means the box is at zero.
- **`zero` / `pause`** — `PW=0` on **every** live channel, link held, run continues.
  Not the stop. `w()`/`w_ch()` clamp to 0 while paused, so every pattern obeys without
  any pattern knowing about pause, and the normal tick doubles as a keepalive at zero.
- **`resume`** — clears `paused` **and** the power-write cache. Without the cache
  clear the driver sees the level as "unchanged" and he stays at zero.
- **`level N`** — moves the whole pattern **shape** so its designed peak lands on N.
  The shape is preserved on purpose: flattening a wave to hit a number throws away the
  scene to hit a figure. The session's ceiling still clamps it, so this tool can never
  raise a limit.
- **`speed N` / `speed --auto`** — locks the **character** axis (MA). A pattern
  normally sweeps MA, and a sweep would quietly undo the decision on its very next
  tick, so the lock overrides the wave instead of racing it.
- **`pattern NAME`** — swaps **the driver's own waveform** mid-run. The session's clock
  is the deadline, not the wave: a swap changes what he feels for the time remaining
  and never restarts the run.
- **`kill`** — zero *and* end the run. The old stop, still the session ender.
- **`bin/k250-zero`, `k250-resume`, `k250-level`, `k250-speed`, `k250-pattern`** — the
  same commands for a human's fingers.
- **`tests/test_control_pause.py`** — 45 checks over all of the above.

### Notes on the three axes

`level`, `speed` and `pattern` are different axes and must not be confused:

| command | axis | what it changes |
|---|---|---|
| `level N` | POWER | where the wave sits; the shape moves, it is not flattened |
| `speed N` | MA (character) | buzz ↔ thump; locked, so a sweep cannot undo it |
| `pattern NAME` | the wave itself | the driver's OWN waveform — **not** the box's `PA` slot |

**`pattern` is not the box's pattern.** On v2 firmware the box refuses pattern (`PA`)
writes over BLE entirely; its own slot is set by hand on the device and nothing in
this project changes it. `pattern` swaps the stream of `PW` values the driver sends.

### Fixed

- **A stale control command was obeyed by the next run.** The control file persists on
  disk, so a fresh driver read the last thing said to its *predecessor* and acted on
  it — a brand-new block began life already paused at zero. Commands older than the
  run are now ignored.
- **`pattern` was missing from the accepted-ack list**, so a successful wave swap
  exited 1. Exit codes are the contract callers check, so a good result must not
  look like a failure.
- **`k250_ble.find()` had a hard-coded 12 s discovery window.** The box only
  advertises while it is awake and parked on Options → Remote App Control, so it
  drops off the air a minute or two after a wake: a hard window loses the race
  whenever the wearer is still walking to the box, and the scene fails on discovery
  with everything else ready. Now overridable with `K250_FIND_TIMEOUT`.

## Earlier

See `git log`. `2.0.x` extracted the v2 protocol work (per-channel zero confirmation,
BLE reader re-sync, loopback binding and an Origin gate on the web bridge).
