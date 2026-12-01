# Training Arenas

Controlled environments for collecting language-guided pet demonstrations, and
for evaluating a policy on the exact same trials.

## Why arenas instead of the game

The full game is timeline-driven: waves and bosses arrive on a global clock, so
no two runs are comparable. An arena is the opposite — one skill, a fixed
layout drawn from a seed, an explicit success criterion, and nothing else on
screen. That is what makes an episode reproducible and a success rate mean
something.

## Structure

```
arenas/
├── base.py       BaseArena  - the one loop, for humans and policies alike
├── tasks.py      Task       - setup / update / status per skill
├── world.py      World      - pet, scripted player, pickups, targets, markers
├── entities.py   DummyTarget, ScriptedPlayer, Marker
└── collect.py    CLI entry point
Utils/
├── observation.py  ObservationBuilder - structured state vector
├── command_bank.py paraphrases per canonical command
├── action_encode.py MultiBinaryActionCodec - the 7-bit action space
└── data_recorder.py per-episode CSV + meta.json + index.csv
```

A human demonstration and a policy rollout run through the *same*
`BaseArena.run_episode`, differing only in the driver (`HumanDriver` reads the
keyboard, `PolicyDriver` calls your model). Same task, same success criterion,
same action space — so a policy's success rate is directly comparable to the
human demonstrations it learned from.

## Action space

Multi-binary, 7 bits, order fixed by `arenas.base.BUTTONS`:

| bit | name   | key   | effect |
|-----|--------|-------|--------|
| 0 | LEFT   | A     | rotate counter-clockwise |
| 1 | RIGHT  | D     | rotate clockwise |
| 2 | UP     | W     | thrust along current heading |
| 3 | DOWN   | S     | thrust backwards |
| 4 | SHOOT  | LCTRL | fire a bullet (6-frame cooldown) |
| 5 | SHIELD | C     | raise the shield |
| 6 | LASER  | X     | hold the laser on |

`sanitize()` cancels LEFT+RIGHT and UP+DOWN, so contradictory labels never
reach the dataset.

Note: an active shield truncates the pet's own laser at the shield radius.
That is game logic, not a bug, but it means SHIELD and LASER are genuinely
exclusive in practice.

## Phase 1 tasks

| task id | skill | success |
|---------|-------|---------|
| `go_forward` / `come_back` / `go_left` / `go_right` / `goto_point` | waypoint navigation | inside the marker for 20 frames |
| `face_target` | heading control | bearing within ±9° for 18 frames |
| `catch_shield` / `catch_life` / `catch_ammo` / `catch_any` | interception | N pickups collected |
| `shoot_target` | bullet use | dummy destroyed |
| `laser_target` | laser use | dummy destroyed |
| `raise_shield` | shield use | shield held 60 frames |
| `stay_with_me` | formation on a moving player | inside the 60–220px band for ≥60% of the episode |

Waypoints are computed relative to where the pet is, so "go left" is a pure
lateral move and "go forward" a pure advance. If the direction word and the
demonstrated motion disagree, the language grounding is learning noise.

Phase 2 (objective commands — take cover, clear the front, engage the tough
ones, cover my advance) reuses this machinery plus real enemy spawns.

## Collecting data

```bash
cd astro-avengers
python -m astro_avengers.arenas.collect --list
python -m astro_avengers.arenas.collect --task go_forward --episodes 5
python -m astro_avengers.arenas.collect --task catch_shield --count 3 --episodes 10
python -m astro_avengers.arenas.collect --curriculum --episodes 3
python -m astro_avengers.arenas.collect --task go_left --episodes 20 --no-frames
```

The arena states the command and you perform it — rather than you typing a
command and the arena guessing what you meant. The phrasing is re-sampled from
`command_bank.py` each episode ("go forward" / "advance" / "push forward"), so
the language encoder cannot collapse into a lookup table.

In-episode keys: `ENTER` finish early, `R` restart (discards), `ESC` discard
and stop. A discarded episode is deleted, not left half-written.

`--seed N` makes episode *i* use seed `N+i`, so a session replays exactly.

## Dataset layout

```
data/trajectories/
├── index.csv                       one row per episode
└── <task>_<timestamp>/
    ├── trajectory.csv              per-frame observations + actions
    ├── meta.json                   command, seed, success, schemas
    └── images/000002.png ...       optional 512x512 frames
```

`trajectory.csv` columns:

* identity — `episode_id, task, canonical, command, frame, t_rel_sec, dt_ms`
* pixel observation — `obs_img` (relative path, forward slashes)
* pose — `x, y, angle_deg`
* **action labels** — `left, right, forward, backward, shoot, shield, laser`
* `progress` — task completion in [0, 1] at that frame
* **structured observation** — 86 columns from `ObservationBuilder`

The structured block holds the pet's own state, the goal, the player, and the
nearest 4 enemies / 4 projectiles / 3 pickups, each as
`(dx, dy, distance, bearing, ...)` **in the pet's frame**. Bearing is
normalised to [-1, 1]: negative means the target is to the pet's left. Relative
framing matters because control is heading-based — in screen coordinates the
policy would have to re-derive its own rotation every frame.

Train from pixels, from the state vector, or both; the recording does not force
the choice. `--no-frames` skips image saving entirely and is much faster.

`meta.json` carries `success` and `termination_reason`. Filter on them:
behaviour cloning over unfiltered play learns the failures too. Failures are
kept rather than discarded — they are the raw material for later preference or
reward modelling.

## Evaluating a policy

```python
from astro_avengers.arenas.base import BaseArena, PolicyDriver
from astro_avengers.arenas.tasks import make_task

arena = BaseArena(fps=60, headless=True, record=False)
driver = PolicyDriver(lambda obs, world: model(obs), arena.codec)

results = [arena.run_episode(make_task("go_forward"), seed=s,
                             driver=driver, prompt=False)
           for s in range(20)]
print(sum(r.success for r in results) / len(results))
```

Set `SDL_VIDEODRIVER=dummy` for true headless batch runs.
