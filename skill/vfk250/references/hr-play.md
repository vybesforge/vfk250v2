# HR play — drive the box off the wearer's live heart rate

**A heart-rate game and a pattern do not run together.** The game sets power and speed itself,
every tick, so the block under it must be the plain `flat` carrier (`--pattern flat`). A block on
any other pattern is REFUSED by `hr_modes` / `hr_drive` with the reason in plain words, and while a
game is running the driver refuses a `pattern` swap to anything but `flat`, and `run_block`
refuses to start a non-flat pattern. One game at a time. Want a pattern again? Stop the game,
then `pattern NAME`.

**One path: `scripts/hr_modes.py`.** It reads the latest HR sample and posts `level` (POWER) /
`speed` (MA) to a RUNNING block over the control channel. One process holds the watch link, one
drives the box — never two watch connections, never a second BLE client.

Choosing a mode's numbers, and the internals you need while debugging a run: `hr-tuning.md`.

## The recipe (four commands — the order is load-bearing)

```bash
python3 scripts/run_block.py --cap CAP --level L --secs S --pattern flat      # 1. BLOCK FIRST (flat carrier)
python3 scripts/hr_link.py                                                    # 2. background it
python3 scripts/hr_drive.py --trace ~/.cache/k250/hr-live.json --feed-only    # 3. background it
python3 scripts/hr_modes.py <mode> --cap CAP --secs S                         # 4. the game
```

- `--cap` and `--secs` are REQUIRED — a mode with no deadline is a runaway on a person. `hr_modes`
  measures a baseline (median of ~6 s of live HR), then proves a driver is listening before it
  drives. Direction is baked into the mode; there is no `DIR` to set.
- **Steps 2 and 3 are BACKGROUND jobs — start them and leave them.** They are long-lived by design.
  Foreground them (or wrap them in `timeout`) and they exit, the trace goes stale, and the mode
  aborts `no fresh HR to calibrate`. The feed can take **~40 s** to attach; a quiet first
  half-minute is normal.
- **Interpreter:** `hr_link` needs only `bluetoothctl`; `hr_drive` and the box scripts need `bleak`
  (`~/.vfk250/bin/python`, or `VK250_PY`).
- **Read `effective:` in the mode's log** — the one-line blurb describes the mode; it does NOT carry
  this run's numbers.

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

`gate` fails QUIETLY — the one trap that reads as success. Check `hr-tuning.md` before running it.

### The live cap — move the scene cap mid-run, no restart

`--cap` is the wearer's **CEILING**: it binds, and it is the block's hardcap. The *scene* cap is
re-read from a state file **every tick** and clamped to that ceiling, so lowering it lands in
~0.5 s and raising it can never pass the wearer's word:

```
~/.cache/k250/hr-session.json      {"cap": 70, ...}
```

Missing, unreadable or nonsense falls back to the ceiling — the safe direction. The clamp is at
the WRITE, so a drop bites immediately even if a game misbehaves. Changing the ceiling itself
still needs a restart; changing the scene cap does not.

### After a game: it HOLDS (the warm hold)

A game that ends NORMALLY zeroes the power and KEEPS the block, the strap and the feed. The next
scene is one `hr_modes` call — **~7 s instead of ~110 s** (adapter cycle, block connect, strap
link, feed attach). A game that FAILS tears everything down instead; half a session is worse than
none. The hold leaves a `hr_link` holder owning the adapter (it is holding the STRAP for you, not
the box — the box's power is independent), so `link_status.py` reports BUSY until you
`hr_link.py --release`. Not a safety problem, an ownership one.

**A warm hold sets the POWER to 0 with `level 0`.** `zero` also writes PW=0 and keeps the
link, but pattern ticks then stay at 0 until an explicit `level N` or `pattern NAME`. There
is no `resume`. The warm hold uses `level 0` so the next scene's own `level` writes restore
power immediately. An HR game's `level` can NOT lift a `zero` (the driver acks it `level-held`
and ignores it); only a person's `level N` or a `pattern NAME` does.

**Two silences:**

| how you silence it | how it comes back |
|---|---|
| `k250_control.py level 0` | the next `level N` |
| `k250_control.py zero` | `level N` or `pattern NAME` (pattern ticks stay at 0 until then) |

## Wire the strap — `hr_link.py` (step 2, then leave it running)

Do this AFTER the block is up: a held discovery owns the adapter, and the block's own scan then
fails `InProgress`. `hr_link.py` REFUSES when no block is running, because getting this order
backwards costs a whole debugging session. `hr_link.py --check` is safe to run at any time.

- **Do not power-cycle the adapter yourself.** `run_block.py` does the ×3 Linux cycle
  before launch (the BlueZ wedge; see `protocol.md`). A cycle mid-scene drops the box.
- The watch MAC is per-wearer: `K250_HR_ADDR` (or `GARMIN_HR_ADDR`), else one MAC in
  `~/.config/k250/hr-watch.addr`. With none it REFUSES — never guess a MAC.
- **No `0x180D` advertiser = the watch is not broadcasting** → re-arm **Broadcast Heart Rate** on
  the watch, screen awake. It cannot be done remotely; phone Bluetooth OFF helps.
- **The broadcast sleeps after a couple of minutes**, link held or not. The mode then reads stale HR
  and HOLDS LOW — that is the failsafe working, not a broken mode. The drop also re-wedges the
  adapter, so the next attempt needs a fresh `run_block` (it cycles first).
- **No HRV from this watch — quote HR only.** The fenix 6X sends HR but no RR intervals (`rr=0`), so
  RMSSD/pNN50 are null.

### When the strap won't connect — in THIS order

1. **`hr_link.py --check`.** A holder that outlived the session that started it OWNS the adapter, and
   every later connect fails `InProgress` / `device not found` — with nothing in those errors saying
   why. `hr_link.py --release` clears it. First suspect, not last.
2. Is the watch actually broadcasting? (Rule above.)
3. Only then look at hardware. **Never write your own scan/connect loop** — it loses the BlueZ race
   by construction. And never power-cycle the radio while a block is running.

## Safety (structural — do not defeat)

- **Stale HR holds LOW, never escalates** — no fresh sample within ~6 s and the level drops to the
  floor and HOLDS; it never climbs on silence. It now SAYS so, once, instead of going silent:
  silence read as "the mode is broken" and cost a live session to diagnose.
- `--cap` is the ceiling (the driver clamps again); MA is clamped 1..99. The live scene cap can
  only ever go UNDER the ceiling.
- STOP rests at 1% with the link held (not a disconnect); SIGINT/SIGTERM rest the same way; one mode
  at a time.
- Killing the controller mid-run may leave the box energised (no dead-man timer) — confirm `PW=0`
  with `k250_stop.py` / `link_status.py` BEFORE restarting.
