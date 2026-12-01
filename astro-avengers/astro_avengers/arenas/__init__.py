"""
Training arenas for the language-guided pet.

Phase 1 (here): primitive commands -- go forward, come back, turn, catch,
shoot, shield, stay with me. Each is a `Task`; one loop in `base.py` runs them
for a human (data collection) or a policy (evaluation).

Phase 2 (next): objective-driven commands -- take cover, clear the front,
engage the tough ones -- which reuse this same machinery plus the scripted
player and real enemy spawns.
"""

from astro_avengers.arenas.base import (
    BaseArena, EpisodeResult, HumanDriver, PolicyDriver, BUTTONS,
)
from astro_avengers.arenas.tasks import TASKS, PHASE_1, make_task
from astro_avengers.arenas.world import World

__all__ = [
    "BaseArena", "EpisodeResult", "HumanDriver", "PolicyDriver", "BUTTONS",
    "TASKS", "PHASE_1", "make_task", "World",
]
