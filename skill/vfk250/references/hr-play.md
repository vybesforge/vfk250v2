# HR play — drive the box off the wearer's live heart rate

**One path: `scripts/hr_modes.py`.** It reads an HR **trace file** and posts `level` (POWER) /
`speed` (MA) to a RUNNING block over the control channel. One process holds the watch link, one drives
the box — never two watch connections, never a second BLE client. No env-var map, no FIFO.

## The recipe (three commands)

```bash
python3 scripts/run_block.py --cap CAP --level L --secs S --pattern flat          # 1. the block (first)
python3 scripts/hr_drive.py --trace ~/.cache/k250/hr-live.jsonl --feed-only       # 2. the HR feed (no box)
python3 scripts/hr_modes.py <mode> --cap CAP --secs S                             # 3. the game
```

`--cap` and `--secs` are REQUIRED — a mode with no deadline is a runaway on a person. `hr_modes`
measures a baseline (median of ~6 s of live HR), then proves a driver is listening before it drives.
Direction is baked into the mode — you do NOT set a `DIR`.

| mode | what it does |
|---|---|
| `mirror` | one stroke per heartbeat; power rides gently with HR |
| `punish` | hold a band around baseline; drift out and it drops |
| `earned` | stay calm under baseline+% for N s to unlock a step; a spike resets and costs ground |
| `gate` | power creeps up; cross baseline+% and it SLAMS to zero, latched until you settle |
| `cooldown` | calmer = softer AND slower, tapering to nothing (aftercare) |
| `mixed` | power DROPS as HR climbs but speed RISES (quiet, frantic) |
| `reverse` | power DOWN and strokes SLOW as HR climbs (pure inverted edging) |
| `tour` | all of the above back to back |

## Wire the strap (feed-only)

`hr_drive.py --feed-only` streams `{"hr":N,"t":...}` JSONL to the trace and NEVER touches the box.

- The watch MAC is per-wearer: `K250_HR_ADDR` (or old `GARMIN_HR_ADDR`), else one MAC in
  `~/.config/k250/hr-watch.addr`. With none it REFUSES — never guess a MAC.
- Advertising is **intermittent**: connect fails `device not found` several times before it lands; the
  watch also stops advertising once CONNECTED and again when its Broadcast-HR toggle sleeps (~10 min).
  **Retry every ~5 s with a SHORT connect timeout (≤15 s), and log every attempt.**
- A scan with no `0x180D` advertiser = the watch is NOT broadcasting → re-arm **Broadcast Heart Rate**
  on the watch (Settings → Sensors & Accessories). It cannot be done remotely.
- Nothing `Connected`, no driver, yet every connect fails → power-cycle the radio
  (`bluetoothctl power off/on`, 3×): a stale link wedges the adapter behind a healthy `Powered: yes`.

## Safety (structural — do not defeat)

- **Stale HR holds LOW, never escalates** — no fresh sample within ~6 s and the level drops to the floor
  and HOLDS; it never climbs on silence.
- `--cap` is the ceiling (the driver clamps again); MA is clamped 1..99.
- STOP rests at 1% with the link held (not a disconnect); SIGINT/SIGTERM rest the same way; one mode at a time.
- Killing the controller mid-run may leave the box energised (no dead-man timer) — confirm `PW=0` with
  `k250_stop.py` / `link_status.py` BEFORE restarting.

## Tune to HIS span

- Bands are a % of a baseline from HIS current HR (median of ~6 s) — the same config fits the body in
  front of it (75 resting vs 95 warmed up).
- **A band must STRADDLE the baseline** — a floor equal to the baseline punishes a resting wearer;
  widen both ways (e.g. base−8 %..base+18 %).
- **A band wider than his real HR span makes the inversion imperceptible** — he occupies a thin slice of
  a linear ruler `pos=(hr-lo)/(hi-lo)`, so power barely moves. Narrow it to his span (rest ~75, worked
  ~100 ⇒ 70→100). Watch the trace to find both ends.
- Rewards must **BUILD** (`<≈+1.5/tick`, ~3–5 %/s); punish drops may be sharp.

## Reading it while it runs

- Poll `ctl.running`, NOT the top-level `running` — that field only reflects launcher-spawned runs, so a
  control-channel mode looks "dead after 4 s" if you read the wrong one.
- `ctl.box.PW` / `.MA` are intermittent write echoes; a `None` snapshot means no frame landed that
  instant. Log HR beside them so the coupling is visible.
- **One message slot:** `control.json` holds a SINGLE message, so posting `level` then `speed`
  back-to-back means the second clobbers the first. Send POWER every tick, CHARACTER only when it moved,
  and wait for each ack (`send()` returns False when nobody answers — prove a driver is listening first).
- MA units: box MA 1..99 (**99 = FASTER on v2**), converted to the `speed` value with `×25`, so a higher
  `speed` is faster. The driver's `speed` help says "higher = slower" (a v1 leftover) — do not trust it.

## v1 legacy — the `hr_follow` pattern (skip on v2)

Not used with v2 firmware. On v1: `hr_follow` is an engine pattern configured by the CONTROLLER's
environment (`K250_HR_TRACE`, `K250_HR_DIR=up|down`, `K250_HR_LO/HI`, `K250_HR_MA_FAST/SLOW`), driven
by a run spec written straight to the FIFO because the launcher cannot express a base..peak range. Its
`MA_FAST`/`MA_SLOW` defaults are v1-convention and BACKWARDS on v2 — rule: **on v2, `MA_FAST` = the HIGH
box value, `MA_SLOW` = the LOW one.**
