"""
Phase-1 tasks: the primitive skills a language-guided pet needs before any
objective-level command ("take cover", "clear the front") can be grounded.

A task owns four things and nothing else:

    setup(world)   what exists when the episode starts
    update(world)  task-specific bookkeeping each frame
    status(world)  (done, success, reason)
    goal_point()   the point the observation vector should highlight

The loop in `arenas/base.py` owns everything else. Adding a task should never
mean copying a game loop again.

`success` is written into every episode's metadata so the dataset can be
filtered: behaviour cloning on unfiltered human play learns the mistakes too.
"""

import math

import pygame

from astro_avengers.const import SCREEN_WIDTH, SCREEN_HEIGHT
from astro_avengers.Utils import command_bank
from astro_avengers.arenas.entities import DummyTarget, Marker, ScriptedPlayer


def resolve_pet_bullets(world, damage=10):
    """Pet bullets damage dummies and hostiles. Returns damage dealt."""
    dealt = 0
    for bullet in list(world.pet.bullets):
        for target in world.enemies():
            rect = getattr(target, "rect", None)
            if rect is not None and rect.colliderect(bullet.rect):
                if hasattr(target, "health"):
                    target.health -= damage
                dealt += damage
                bullet.kill()
                break
    return dealt


class Task(object):
    """Base class. Subclasses override setup/update/status."""

    name = "task"
    canonical = "freestyle"
    max_seconds = 30.0
    hold_frames = 20

    def __init__(self, **params):
        self.params = params
        self.reason = ""

    # ------------------------------------------------------------- lifecycle
    def setup(self, world):
        pass

    def update(self, world):
        pass

    def status(self, world):
        """Return (done, success, reason). success may be None for 'unscored'."""
        return (False, None, "")

    # ------------------------------------------------------------- reporting
    def goal_point(self, world):
        return None

    def progress(self, world):
        return 0.0

    def hud(self, world):
        return []

    def command(self, rng):
        return command_bank.sample(self.canonical, rng)

    def describe(self):
        return self.name

    # ---------------------------------------------------------------- helper
    def _timeout(self, world, fps):
        return world.frame >= int(self.max_seconds * fps)


# --------------------------------------------------------------------------
# Navigation
# --------------------------------------------------------------------------
class NavigateTask(Task):
    """Reach a waypoint and hold there. The ground floor of every other skill."""

    name = "navigate"
    max_seconds = 25.0
    hold_frames = 20

    @staticmethod
    def waypoint_for(direction, pet):
        """
        Waypoints are relative to where the pet actually is, not to fixed
        screen positions: "go left" has to mean a pure lateral move and
        "go forward" a pure advance, or the command word and the demonstrated
        motion stop matching -- which is the one thing the dataset must get right.
        """
        if direction == "go_forward":
            return (pet.x, max(130, pet.y - 420))
        if direction == "go_left":
            return (140, pet.y)
        if direction == "go_right":
            return (SCREEN_WIDTH - 140, pet.y)
        return pet.START_POS  # come_back

    def __init__(self, direction="go_forward", radius=55, **params):
        Task.__init__(self, **params)
        self.canonical = direction
        self.direction = direction
        self.radius = radius
        self.marker = None
        self._held = 0

    def setup(self, world):
        if self.direction == "come_back":
            # Start away from home so "come back" is a real displacement.
            world.pet.x, world.pet.y = world.random_point(margin=160)
            world.pet.rect.center = (int(world.pet.x), int(world.pet.y))
            target = self.waypoint_for("come_back", world.pet)
        elif self.direction == "goto_point":
            target = world.random_point(margin=150)
        else:
            target = self.waypoint_for(self.direction, world.pet)

        self.marker = world.add_marker(
            Marker(target[0], target[1], radius=self.radius, label="goal"))
        self._held = 0

    def update(self, world):
        if self.marker.contains((world.pet.x, world.pet.y)):
            self._held += 1
        else:
            self._held = 0

    def goal_point(self, world):
        return self.marker.pos if self.marker else None

    def progress(self, world):
        return min(1.0, self._held / float(self.hold_frames))

    def status(self, world):
        if self._held >= self.hold_frames:
            return (True, True, "reached")
        return (False, None, "")

    def hud(self, world):
        dist = math.hypot(self.marker.x - world.pet.x, self.marker.y - world.pet.y)
        return ["distance: %d px | holding %d/%d" % (dist, self._held, self.hold_frames)]


# --------------------------------------------------------------------------
# Aiming
# --------------------------------------------------------------------------
class AimTask(Task):
    """
    Point at a target and hold the heading.

    Isolated from movement on purpose: control is heading-based, so rotation
    gates every other skill. A policy that cannot aim cannot shoot or catch.
    """

    name = "aim"
    canonical = "face_target"
    max_seconds = 20.0
    hold_frames = 18

    def __init__(self, tolerance_deg=9.0, **params):
        Task.__init__(self, **params)
        self.tolerance = tolerance_deg
        self.target = None
        self._held = 0
        self._bearing = 0.0

    def setup(self, world):
        pet = world.pet
        for _ in range(40):
            point = world.random_point(margin=130)
            if math.hypot(point[0] - pet.x, point[1] - pet.y) > 260:
                break
        self.target = world.add_target(DummyTarget(point[0], point[1], health=10 ** 6))
        self._held = 0

    def update(self, world):
        from astro_avengers.Utils.observation import relative_to
        self._bearing = relative_to(world.pet, self.target.rect.center)[3] * 180.0
        if abs(self._bearing) <= self.tolerance:
            self._held += 1
        else:
            self._held = 0

    def goal_point(self, world):
        return self.target.rect.center if self.target else None

    def progress(self, world):
        return min(1.0, self._held / float(self.hold_frames))

    def status(self, world):
        if self._held >= self.hold_frames:
            return (True, True, "aimed")
        return (False, None, "")

    def hud(self, world):
        return ["bearing: %+.1f deg (need +-%.0f) | holding %d/%d"
                % (self._bearing, self.tolerance, self._held, self.hold_frames)]


# --------------------------------------------------------------------------
# Catching
# --------------------------------------------------------------------------
class CatchTask(Task):
    """Collect N falling pickups of a given kind."""

    name = "catch"
    max_seconds = 60.0

    KIND_TO_CANONICAL = {
        "shield": "catch_shield",
        "life": "catch_life",
        "ammo": "catch_ammo",
        "any": "catch_any",
    }

    def __init__(self, kind="shield", count=3, **params):
        Task.__init__(self, **params)
        self.kind = kind
        self.count = int(count)
        self.canonical = self.KIND_TO_CANONICAL.get(kind, "catch_any")
        self.caught = 0

    def setup(self, world):
        world.add_gla(shield=120, life=90, ammo=45)
        self.caught = 0

    def _targets(self, world):
        gla = world.gla
        if self.kind == "shield":
            return gla.shields
        if self.kind == "life":
            return gla.lives
        if self.kind == "ammo":
            return gla.ammunitions
        return gla.shields + gla.lives + gla.ammunitions

    def update(self, world):
        pet_rect = world.pet.rect
        if self.kind == "any":
            pools = [world.gla.shields, world.gla.lives, world.gla.ammunitions]
        else:
            pools = [self._targets(world)]
        for pool in pools:
            for item in pool[:]:
                if pet_rect.colliderect(item.rect):
                    pool.remove(item)
                    self.caught += 1

    def goal_point(self, world):
        items = self._targets(world) if self.kind != "any" else world.items()
        if not items:
            return None
        pet = world.pet
        nearest = min(items, key=lambda i: math.hypot(
            i.rect.centerx - pet.x, i.rect.centery - pet.y))
        return nearest.rect.center

    def progress(self, world):
        return min(1.0, self.caught / float(self.count))

    def status(self, world):
        if self.caught >= self.count:
            return (True, True, "caught_all")
        return (False, None, "")

    def command(self, rng):
        phrase = command_bank.sample(self.canonical, rng)
        return "%s x%d" % (phrase, self.count) if self.count > 1 else phrase

    def hud(self, world):
        return ["caught %d/%d (%s)" % (self.caught, self.count, self.kind)]


# --------------------------------------------------------------------------
# Weapons
# --------------------------------------------------------------------------
class WeaponTask(Task):
    """
    Teach the three non-movement bits: SHOOT, LASER, SHIELD.

    shoot / laser  -> destroy a stationary dummy with that weapon
    shield         -> hold the shield up for a sustained window
    """

    name = "weapon"
    max_seconds = 35.0

    MODES = {
        "shoot": ("shoot_target", 80),
        "laser": ("laser_target", 220),
        "shield": ("raise_shield", 0),
    }

    def __init__(self, mode="shoot", hold_seconds=1.5, **params):
        Task.__init__(self, **params)
        self.mode = mode
        self.canonical, self._target_health = self.MODES.get(mode, self.MODES["shoot"])
        self.hold_seconds = hold_seconds
        self.target = None
        self._shield_frames = 0
        self._shield_needed = 60

    def setup(self, world):
        if self.mode == "shield":
            self._shield_frames = 0
            return
        pet = world.pet
        for _ in range(40):
            point = world.random_point(margin=140)
            if math.hypot(point[0] - pet.x, point[1] - pet.y) > 230:
                break
        self.target = world.add_target(
            DummyTarget(point[0], point[1], health=self._target_health))

    def update(self, world):
        if self.mode == "shield":
            if world.pet.shield_active:
                self._shield_frames += 1
            return
        if self.mode == "shoot":
            resolve_pet_bullets(world, damage=10)
        # laser damage is applied by NewPet.draw_laser during the draw step

    def goal_point(self, world):
        if self.target is not None and self.target.health > 0:
            return self.target.rect.center
        return None

    def progress(self, world):
        if self.mode == "shield":
            return min(1.0, self._shield_frames / float(self._shield_needed))
        if self.target is None:
            return 0.0
        return 1.0 - max(0.0, self.target.health / float(self.target.max_health))

    def status(self, world):
        if self.mode == "shield":
            if self._shield_frames >= self._shield_needed:
                return (True, True, "shield_held")
            return (False, None, "")
        if self.target is not None and self.target.health <= 0:
            return (True, True, "target_destroyed")
        return (False, None, "")

    def hud(self, world):
        if self.mode == "shield":
            return ["shield held %d/%d frames" % (self._shield_frames, self._shield_needed)]
        hp = self.target.health if self.target else 0
        return ["target hp: %d (%s)" % (max(0, hp), self.mode)]


# --------------------------------------------------------------------------
# Formation -- the bridge into phase 2
# --------------------------------------------------------------------------
class StayWithTask(Task):
    """
    Hold station near a moving player ship.

    This is the first task whose correct answer depends on the human rather
    than on a fixed point, which is exactly what phase-2 commands assume.
    """

    name = "stay_with"
    canonical = "stay_with_me"
    max_seconds = 30.0

    def __init__(self, min_dist=60, max_dist=220, required_ratio=0.6, **params):
        Task.__init__(self, **params)
        self.min_dist = min_dist
        self.max_dist = max_dist
        self.required_ratio = required_ratio
        self._in_band = 0
        self._out_streak = 0
        self._dist = 0.0

    def setup(self, world):
        behaviour = world.rng.choice(["advance", "strafe", "patrol"])
        world.add_player(ScriptedPlayer(pet=world.pet, behaviour=behaviour, speed=2.0))
        self._in_band = 0
        self._out_streak = 0

    def update(self, world):
        player = world.player
        self._dist = math.hypot(player.rect.centerx - world.pet.x,
                                player.rect.centery - world.pet.y)
        if self.min_dist <= self._dist <= self.max_dist:
            self._in_band += 1
            self._out_streak = 0
        else:
            self._out_streak += 1

    def goal_point(self, world):
        return world.player.rect.center if world.player else None

    def progress(self, world):
        if world.frame == 0:
            return 0.0
        return min(1.0, (self._in_band / float(world.frame)) / self.required_ratio)

    def status(self, world):
        if self._out_streak > 180:
            return (True, False, "lost_formation")
        return (False, None, "")

    def final_success(self, world):
        if world.frame == 0:
            return False
        return (self._in_band / float(world.frame)) >= self.required_ratio

    def hud(self, world):
        ratio = self._in_band / float(max(1, world.frame))
        return ["distance: %d px (want %d-%d) | in band %.0f%%"
                % (self._dist, self.min_dist, self.max_dist, ratio * 100)]


# --------------------------------------------------------------------------
# Unscored free play (preserves the original freestyle workflow)
# --------------------------------------------------------------------------
class FreestyleTask(Task):
    name = "freestyle"
    canonical = "freestyle"
    max_seconds = 600.0

    def command(self, rng):
        return "FREE_STYLE"

    def hud(self, world):
        return ["free play - ENTER to save, ESC to discard"]


# --------------------------------------------------------------------------
# Registry
# --------------------------------------------------------------------------
TASKS = {
    "go_forward": lambda **kw: NavigateTask(direction="go_forward", **kw),
    "come_back": lambda **kw: NavigateTask(direction="come_back", **kw),
    "go_left": lambda **kw: NavigateTask(direction="go_left", **kw),
    "go_right": lambda **kw: NavigateTask(direction="go_right", **kw),
    "goto_point": lambda **kw: NavigateTask(direction="goto_point", **kw),

    "face_target": lambda **kw: AimTask(**kw),

    "catch_shield": lambda **kw: CatchTask(kind="shield", **kw),
    "catch_life": lambda **kw: CatchTask(kind="life", **kw),
    "catch_ammo": lambda **kw: CatchTask(kind="ammo", **kw),
    "catch_any": lambda **kw: CatchTask(kind="any", **kw),

    "shoot_target": lambda **kw: WeaponTask(mode="shoot", **kw),
    "laser_target": lambda **kw: WeaponTask(mode="laser", **kw),
    "raise_shield": lambda **kw: WeaponTask(mode="shield", **kw),

    "stay_with_me": lambda **kw: StayWithTask(**kw),

    "freestyle": lambda **kw: FreestyleTask(**kw),
}

PHASE_1 = [
    "go_forward", "come_back", "go_left", "go_right", "goto_point",
    "face_target",
    "catch_shield", "catch_life", "catch_ammo", "catch_any",
    "shoot_target", "laser_target", "raise_shield",
    "stay_with_me",
]


def make_task(name, **params):
    if name not in TASKS:
        raise KeyError("unknown task %r (known: %s)" % (name, ", ".join(sorted(TASKS))))
    return TASKS[name](**params)
