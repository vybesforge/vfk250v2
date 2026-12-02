# Next session — end-to-end test of 3.x, on the box

**Written 2026-12-01 by the session that made the changes. DELETE THIS FILE once 3.x is
published.** It is a handoff, not documentation.

Read this top to bottom before touching the box. Everything in it is a thing that was
changed this session and has *not* been felt by a human.

---

## Where things stand

| | |
|---|---|
| `~/vfk250` | the skill. **Version 3.0.4.** Everything since 2.3.4 is unpushed (`git log --oneline origin/master..HEAD` — count it, don't trust this line), so the wearer has never run any of it |
| `~/vfk250-web` | the web app, extracted into its own repo this session (13 commits, **no remote yet**) |
| the box | `Kx250-4S`, fw `2.00.09--v2.00.09`, last left at rest with no driver running |
| pushed | nothing, either repo |

Repo names on the org, verified by HTTP rather than assumed:

- `vybesforge/vfk250v2` — **this skill repo** (the real one).
- `vybesforge/vfk250` — exists, but it is the abandoned attempt (the local remote for it is
  nicknamed `vfk250-mistake`). Do not link to it.
- `vybesforge/vfk250-web` — free. That is the intended home of `~/vfk250-web`.

## Why this needs a human at the box

Three changes this session are **invisible to code review and to the test suite**:

1. **The MA axis was rewritten (3.0.0).** The engine used to carry a second `0..2500` axis
   running `0` = buzziest, against the box's `0..100` running `0` = slowest, and `ma()`
   inverted to bridge them. Both axes are gone: patterns just write the box's own numbers.
   The suite proves the *values* are what they were before the refactor
   (`tools/ma_stream_diff.py`: 57 of 65 patterns byte-identical), but nothing in software can
   prove the **direction is the one the names promise**. That is a feel test.
2. **The stop path confirms by READING now (2.6.0).** It used to trust the echo of its own
   write. `k250_stop.py` now asks the box what it is at, and only a box-reported zero counts.
3. **The whole live-control surface changed shape (3.0.2).** One dispatcher (`scripts/k250`),
   the five old names as aliases, and the `pause` verb deleted.
4. **The prose was swept for direction words (3.0.4).** Flipping the values in 3.0.0 left
   ~17 docstrings, comments and log lines still saying "the top of the axis" for what is now
   the *buzz* end, and "MA=0" for a pattern that writes 100 — the code was right and the words
   lied. All fixed, and behaviour is proven unchanged (65/65 identical MA streams). **If any
   pattern's description still reads as if low = buzzy, that is a bug, not a style choice.**

A wrong MA direction fails **silently** — nothing rescales any more, so an over-scale value
just clamps to the top and sits there looking fine in the log.

---

## Before you start

```bash
export VK250_PY=~/.vfk250/bin/python        # must have bleak
cd ~/vfk250
python3 skill/vfk250/scripts/link_status.py # expect IDLE: no drivers, controller_count 0
for t in tests/test_*.py; do python3 "$t" >/dev/null || echo "FAIL $t"; done   # expect none
```

From the wearer, **in this session**:

- a **ceiling** (percent). None stated → ask once and do not drive.
- **stop word** (default `red`) — absolute, instant zero, quiet aftercare after.
- confirmation that the box's hardware **`MP`** is set where he wants it. Software ceilings
  are defence in depth; `MP` is the cap an AI cannot exceed.
- box on **Options → Remote App Control** (that is when it advertises), pads on **ch1 only**
  unless he says ch2 is wired *and* placed, loop complete, seated. Never across the chest.

Keep power boring for most of this: **12–20%**, flat, patterns whose point is the character.
The whole session is about *feel*, not intensity.

---

## The tests, in order

### 1. The axis — the one that matters

```bash
python3 skill/vfk250/scripts/run_block.py --cap 15 --level 12 --secs 60 --pattern speed_sweep
```

Power is flat; only MA moves. It sine-sweeps the whole axis, ~20 s per pass.

- **PASS**: the **buzz is at the START** of each pass — it opens up fast and buzzy, then
  thickens and slows into the heavy end, and comes back.
- **FAIL**: it starts slow/thumpy and *tightens* into a buzz. That means the axis is
  inverted again and every one of the 65 patterns is running its gesture backwards.

Then one named pattern, to confirm the docstrings are honest about their own gesture.
`verge` alternates by design: a **long buzzy hover** at base power (MA 100, 4–7 s), then a
**short heavy push** at peak (MA 0, ~1 s), then back.

```bash
python3 skill/vfk250/scripts/run_block.py --cap 15 --level 14 --secs 90 --pattern verge
```

- **PASS**: the long stretches are buzzy and the short pushes are heavy.
- **FAIL**: inverted — the long stretches drag heavy and the pushes buzz. Same fault as above.

Read the log whole — do not grep around it (repeated `STATE:` lines collapse to
`(previous repeated xN)`). Expect `PLAY speed_sweep base=12 peak=12`, `MA` echoes moving, and
a fresh `STATE: {"PW": 0}` with `all zeroed (ended)` at the end.

### 2. The stop path — zero confirmed by reading

While a block is running:

```bash
"$VK250_PY" skill/vfk250/scripts/k250_stop.py
```

- **PASS**: a `STOPPED:` line naming each channel **and how it was confirmed** —
  `([1] read)` if it was already at zero, `([1] zeroed, then read)` if it had to be brought
  down. Exit 0.
- **FAIL**: exit 1 / `UNCONFIRMED` → **the box may still be energised**. Physical power-off
  (hold any knob ~2 s). Do not retry, do not escalate.

Then the between-beats pair, which must not be confused with the stop:

```bash
skill/vfk250/scripts/k250 zero      # power to 0, LINK HELD, scene alive
#   -> the box's LCD shows 0 and the run is still going (the log keeps ticking)
skill/vfk250/scripts/k250 resume    # back to the pattern's own level
```

- **PASS**: `zero` drops the box to 0 without ending the run; `resume` brings the level back.
- Also check exit 2: run `k250 level 20` with **no** driver running → it must exit 2, send
  nothing, and say so. Exit 2 is *never* a zero.

### 3. The dispatcher and the aliases

```bash
skill/vfk250/scripts/k250 --help          # the verb list, exit 0
skill/vfk250/scripts/k250 status          # last ack; no BLE, no box
skill/vfk250/scripts/k250-speed 60        # alias -> must behave exactly like `k250 speed 60`
skill/vfk250/scripts/k250 pause           # must exit 2: the verb is gone on purpose
```

### 4. The speed lock

```bash
skill/vfk250/scripts/k250 speed 80        # lock character
```

- **PASS**: the box's own LCD reads **MA 80**, and the ack/log agrees (`SPEED -> 80 locked`).
  Higher MA = faster/tighter. The pattern's own MA sweep must no longer be able to move it.
- `skill/vfk250/scripts/k250 speed --auto` releases it and the wave drives character again.

### 5. Dual channel — only if he says ch2 is wired and placed

```bash
python3 skill/vfk250/scripts/run_block.py --cap 40 --level 25 --secs 120 --pattern swell \
                                          --cap2 20 --level2 10 --pattern2 tide
```

- **PASS**: each channel keeps its own numbers — ch2 never inherits ch1's, and the per-channel
  echoes in the log are distinct. Set each driven channel's box Pattern slot to **Manual by
  hand** first (the box refuses `PA` writes; a blank slot rejects power; a patterned slot runs
  its own generator on top of ours).
- Start a freshly wired channel at ≈10% and look at the echoes before raising anything.

### 6. Heart rate — only if the strap is on

Four steps, in this order, and **read `references/hr-play.md` first**:

1. `run_block.py ...` — the block FIRST.
2. `hr_link.py` — background it, leave it (`--check` any time).
3. `hr_drive.py --trace ~/.cache/k250/hr-live.jsonl --feed-only` — background it too; a quiet
   first ~40 s is NORMAL, do not kill it.
4. `hr_modes.py gate --cap N --secs S` — the game, in the foreground.

- **PASS**: the log's `effective:` bands, a beat per heartbeat, and power/character both
  actually moving. The games send `ma` now (not `box_ma`) — if a game acks but nothing moves,
  that is the thing to check.
- If the strap will not connect: `hr_link.py --check` FIRST (a held link outlives its session
  and owns the adapter). Never hand-roll a scan, never power-cycle the radio mid-scene.

### 7. The web app — only if you are publishing it this session

```bash
cd ~/vfk250-web
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
VK250_PY=~/.vfk250/bin/python .venv/bin/python server.py    # http://localhost:6868
```

- **PASS**: `[ok] stim whitelist (8 patterns) is a subset of the driver's 65` at startup — that
  is the drift check reaching into `~/vfk250/skill/vfk250/scripts/`. Safety gate first, ceilings
  from the page, and a block launched from the page appears in the panel after a server restart.
- It spawns the driver scripts with `VK250_PY`; its `config.yaml → k250` assumes the two repos
  sit side by side. Nothing is copied between them.

---

## Record

| # | test | result | notes |
|---|---|---|---|
| 1 | MA direction (`speed_sweep`) | | |
| 1b | a named pattern's gesture (`verge`) | | |
| 2 | stop confirms by reading | | |
| 2b | zero / resume / exit-2 | | |
| 3 | dispatcher + aliases | | |
| 4 | speed lock | | |
| 5 | dual channel | | |
| 6 | HR play | | |
| 7 | web app | | |

## If something fails

- **Gestures backwards** → the axis inversion came back. `tests/test_speed_axis.py` guards the
  literals; check it still passes, then look for a rescale in `ma()`.
- **Stop says UNCONFIRMED** → the box is not answering reads. Treat as energised; power off by
  hand. Then `link_status.py` and check the link before anything else.
- **A pattern writes nothing** → `tools/ma_stream_diff.py` against the committed capture. A
  pattern that writes no MA at all is normal for six of them (`climb`, `dice`, `edge`,
  `stutter`, `tide`, `trap` — power-only patterns).
- **Anything that looks like a slow disk or a stuck model** → check for leaked headless Chrome
  or a `journalctl` loop first.

## Then — publishing (both repos, only when he says go)

```bash
cd ~/vfk250   && git push origin master          # everything since 2.3.4 (origin = vfk250v2)
gh repo create vybesforge/vfk250-web --public --source ~/vfk250-web --push
```

Before pushing either: `docs/ON-THE-BOX.md` is the gate, and the personal-leak scan used this
session was

```bash
grep -rniE "pepper|dylan|billie|physicalai|derp|/home/[a-z]+|token|secret|password" . \
  | grep -v '^\./\.git/' | grep -vE "max_tokens"
```

— the skill repo needed one scrub from it (`references/hr-play.md`), so run it, do not assume.
