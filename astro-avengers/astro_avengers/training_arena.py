"""
Back-compatible front end for the original three scenarios.

The loops that used to live here have moved into `astro_avengers.arenas`:
one shared loop (`arenas/base.py`) plus one small `Task` per scenario
(`arenas/tasks.py`). This module stays so existing commands keep working, and
so that `python -m astro_avengers.training_arena` still starts a session.

New work should use the richer entry point, which records structured
observations, success labels and episode metadata:

    python -m astro_avengers.arenas.collect --list
    python -m astro_avengers.arenas.collect --task go_forward --episodes 5
"""

import re
import sys

from astro_avengers.arenas.base import BaseArena


def parse_catch_spec(command_text):
    """
    "catch shield 5" -> ("shield", 5), "collect life x3" -> ("life", 3).

    Kept as a module-level helper so a typed command can still be turned into
    task parameters.
    """
    text = (command_text or "").lower()

    kind = "any"
    if "shield" in text:
        kind = "shield"
    elif "life" in text or "health" in text:
        kind = "life"
    elif "ammo" in text or "ammunition" in text or "bullet" in text:
        kind = "ammo"

    match = re.search(r"\d+", text)
    count = int(match.group(0)) if match else 5
    return kind, max(1, min(999, count))


class Arena(object):
    """Thin wrapper over `BaseArena` with the original method names."""

    def __init__(self, fps=60, headless=False, save_frames=True,
                 save_every_n_frames=2, out_dir="data/trajectories"):
        self.arena = BaseArena(
            fps=fps,
            headless=headless,
            save_frames=save_frames,
            save_every_n_frames=save_every_n_frames,
            out_dir=out_dir,
            caption="Training Arena",
        )

    parse_catch_spec = staticmethod(parse_catch_spec)

    def navigation(self, episodes=1, seed=None):
        """Waypoint navigation on an empty map."""
        return self.arena.run_session("go_forward", episodes=episodes, seed=seed)

    def catch_gla(self, kind="shield", count=3, episodes=1, seed=None):
        """Catch falling GLA pickups."""
        task_name = "catch_%s" % kind if kind in ("shield", "life", "ammo") else "catch_any"
        return self.arena.run_session(task_name, episodes=episodes, seed=seed,
                                      task_params={"count": count})

    def freestyle(self, episodes=1):
        """Unscored free play; ENTER saves, ESC discards."""
        return self.arena.run_session("freestyle", episodes=episodes, prompt=False)


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    scenario = argv[0] if argv else "freestyle"
    arena = Arena(fps=60)
    runner = {
        "navigation": arena.navigation,
        "catch": arena.catch_gla,
        "catch_gla": arena.catch_gla,
        "freestyle": arena.freestyle,
    }.get(scenario)
    if runner is None:
        print("usage: python -m astro_avengers.training_arena "
              "[navigation|catch_gla|freestyle]")
        return 2
    for result in runner():
        print(result, "->", result.path or "(not saved)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
