"""
Data-collection entry point.

    python -m astro_avengers.arenas.collect --list
    python -m astro_avengers.arenas.collect --task go_forward --episodes 5
    python -m astro_avengers.arenas.collect --task catch_shield --count 3 --episodes 10
    python -m astro_avengers.arenas.collect --curriculum --episodes 2

In-episode keys: W/S move, A/D rotate, LCTRL shoot, C shield, X laser,
ENTER finish early, R restart (discards), ESC discard and stop.
"""

import argparse
import sys

from astro_avengers.arenas.base import BaseArena
from astro_avengers.arenas.tasks import PHASE_1, TASKS


def build_parser():
    parser = argparse.ArgumentParser(description="Collect pet demonstrations.")
    parser.add_argument("--task", default="go_forward",
                        help="task id (see --list)")
    parser.add_argument("--episodes", type=int, default=1)
    parser.add_argument("--seed", type=int, default=None,
                        help="base seed; episode i uses seed+i, so runs replay")
    parser.add_argument("--fps", type=int, default=60)
    parser.add_argument("--count", type=int, default=None,
                        help="pickups to catch, for the catch_* tasks")
    parser.add_argument("--out-dir", default="data/trajectories")
    parser.add_argument("--every", type=int, default=2,
                        help="save one observation image every N frames")
    parser.add_argument("--no-frames", action="store_true",
                        help="skip image saving (structured state only, much faster)")
    parser.add_argument("--no-prompt", action="store_true",
                        help="skip the command screen between episodes")
    parser.add_argument("--curriculum", action="store_true",
                        help="run every phase-1 task in order")
    parser.add_argument("--list", action="store_true", help="list tasks and exit")
    return parser


def main(argv=None):
    args = build_parser().parse_args(argv)

    if args.list:
        print("phase-1 tasks:")
        for name in PHASE_1:
            print("  " + name)
        print("\nother:")
        for name in sorted(set(TASKS) - set(PHASE_1)):
            print("  " + name)
        return 0

    tasks = PHASE_1 if args.curriculum else [args.task]
    for name in tasks:
        if name not in TASKS:
            print("unknown task: %s (try --list)" % name)
            return 2

    arena = BaseArena(
        fps=args.fps,
        record=True,
        save_frames=not args.no_frames,
        save_every_n_frames=args.every,
        out_dir=args.out_dir,
    )

    all_results = []
    for name in tasks:
        params = {}
        if args.count is not None and name.startswith("catch_"):
            params["count"] = args.count

        results = arena.run_session(
            name,
            episodes=args.episodes,
            seed=args.seed,
            prompt=not args.no_prompt,
            task_params=params,
        )
        all_results.extend(results)

        for result in results:
            print("%-14s %-28s success=%-5s %-16s %4d frames  %s"
                  % (result.task, result.command, result.success, result.reason,
                     result.frames, result.path or "(not saved)"))
        if results and results[-1].reason == "quit":
            break

    scored = [r for r in all_results if r.success is not None]
    if scored:
        wins = sum(1 for r in scored if r.success)
        print("\n%d/%d episodes successful (%.0f%%)"
              % (wins, len(scored), 100.0 * wins / len(scored)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
