# Operating sheet

One page. Everything an operator — or a small model — needs to drive the box
safely. If you are a model reading this: follow it literally, do not improvise,
and never invent a command that is not on this page.

## 0. Before anything

You need a `python3` with `bleak` installed (see `requirements.txt`). Call it `$PY`:

```bash
PY=python3          # or the path to a venv python that has bleak
```

All commands below are run from `skill/vfk250/` — adjust the path if you are
somewhere else.

Ask the wearer for their **power ceiling** and use it. A ceiling from another
session is not permission. If no ceiling was given *in this session*, ask and do
not drive.

The wearer's stop word overrides everything. Default is `red`.

## 1. Start a run

```bash
"$PY" scripts/run_block.py --cap <CEILING> --level <LEVEL> --secs <SECONDS> --pattern <WAVE>
```

- `--secs` 15 for a first test; 480–600 for a scene you want to carry.
- The launcher **returns immediately** while playback runs detached.
  **Never** wrap it in `timeout` and never pipe it to `head` — that kills a long
  scene after a few seconds.
- Read the log it prints for `PLAY <wave> ...` and then `STATE: {"PW": N}`.
- **The log is compact on purpose** — repeated identical `STATE:` lines collapse to
  one line plus `(previous repeated xN)`, so a whole five-minute run is ~200 tokens
  instead of ~12,000. Read it whole; do not `grep` around it. A `PW: 0` always
  appears on a change, which is what confirms a stop.
- **Do not start a second run while one is going.**

## 2. Change it while it runs

The run owns the box's only BLE link, so you do **not** reconnect. You message it.

| want | command | notes |
|---|---|---|
| drop to zero, keep the session | `scripts/k250_control.py zero` | link held; `resume` brings him back |
| bring him back | `scripts/k250_control.py resume` | back to the pattern's level |
| change the level | `scripts/k250_control.py level 34` | **POWER**. shape preserved |
| lock the character | `scripts/k250_control.py speed 80` | **MA**, the box's 0..100; higher = faster. `speed --auto` releases it |
| swap the wave | `scripts/k250_control.py pattern tease` | the DRIVER's wave, not the box's slot |
| end it | `scripts/k250_control.py kill` | zero **and** end the run |
| look, don't touch | `scripts/k250_control.py status` | no BLE at all |

`bin/k250-zero`, `bin/k250-resume`, `bin/k250-level`, `bin/k250-speed`,
`bin/k250-pattern` are the same commands.

**The three axes are different things. Do not substitute one for another:**

- `level` = POWER — how strong.
- `speed N` = MA — the *character*, the box's 0..100 (higher = a faster, tighter stroke). Not strength.
- `pattern` = which waveform the driver is sending.

## 3. Ending

```bash
"$PY" scripts/k250_stop.py      # the KILL: zeroes every plugged channel and ends the run
```

- **Exit 0** = the box echoed `PW=0` on every plugged channel. Done.
- **Exit 1** = UNCONFIRMED — the box may still be energised. Have the wearer
  **hold any knob on the box for ~2 seconds** to power it off physically.
- **Exit 4** = the link died and the reconnect-to-zero also failed. Same as 1:
  physical power-off. Never treat exit 4 as success.

## 4. Exit codes you must not misread

| code | meaning | what to do |
|---|---|---|
| 0 | the driver did it, and for a stop, the box confirmed zero | continue |
| 1 (stop) | **UNCONFIRMED** — may still be energised | physical power-off |
| 2 (control) | **NO DRIVER ANSWERED** — nothing was sent, power unchanged | not a zero; check whether a run is live |
| 4 (stop) | zeroing unconfirmed after a link drop | physical power-off |

`2` from a control command is **not** a failure of the box and **not** a zero.
It means nothing was listening to send it.

## 5. Hard rules — never break these

1. **Never a pad path across the chest or through the heart.**
2. Never on broken, irritated or numb skin, or where it cannot be felt.
3. Never while plugged into mains power.
4. Loops and pads stay **loose** — circulation at the electrode is the only thing
   here that causes real injury.
5. Stop if it **burns** rather than stings, or if the skin does not settle back
   to normal.
6. **Feeling nothing is a fault, not an invitation.** Power DOWN first, then check
   pads seated, cable attached, loop complete. Never raise power to diagnose silence.
7. One BLE client at a time. If `link_status.py` says BUSY, an owner exists —
   **BUSY never means zero.**
8. Never `SIGKILL` a driver: the box holds its last power with no dead-man switch.

## 6. When it will not connect

The box only advertises while it is **awake** and on **Options → Remote App
Control**. It sleeps off that screen within a minute or two.

- Wake it: press a knob ~1 second (side LED glows red), put it on that screen.
- Give discovery a longer window: `K250_FIND_TIMEOUT=90` before the command.
- If scans start failing with `org.bluez.Error.InProgress`, the adapter has a
  leaked discovery session: `bluetoothctl power off; sleep 2; bluetoothctl power on`.
- Never hardcode a device address — it rotates on every power cycle.

## 7. Check state without touching anything

```bash
"$PY" scripts/link_status.py            # who owns the link; no BLE
"$PY" scripts/k250_control.py status    # last command + the driver's ack; no BLE
```
