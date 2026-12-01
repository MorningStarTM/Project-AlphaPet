"""
Structured observation builder.

The recorded frame (a 512x512 PNG) is only half of an observation: objective
commands like "take cover" or "clear the area in front" are functions of where
the threats are, not of the pet's own pose. This module turns the live world
into a fixed-width, fixed-order numeric vector that sits next to the image in
the trajectory CSV.

Everything an agent is told about another object is expressed *in the pet's own
frame*, because the pet's movement model is heading-based (`NewPet.move()`
projects velocity through `self.angle`). Screen coordinates would force the
policy to re-derive that rotation itself.

Conventions
-----------
* positions      -> normalised to [0, 1] by screen width / height
* distances      -> normalised by the screen diagonal
* bearings       -> degrees / 180, in [-1, 1]
                    negative = target lies to the pet's LEFT  (press LEFT)
                    positive = target lies to the pet's RIGHT (press RIGHT)
                    0        = dead ahead
* "present" flag -> 1.0 when the slot holds a real object, 0.0 when padded
"""

import math
from collections import OrderedDict

from astro_avengers.const import SCREEN_WIDTH, SCREEN_HEIGHT

SCREEN_DIAG = math.hypot(SCREEN_WIDTH, SCREEN_HEIGHT)

# Stable integer ids so the type column means the same thing across episodes.
ENTITY_TYPES = {
    "unknown": 0,
    "enemyflight": 1,
    "scrapper": 2,
    "doubler": 3,
    "decepticon": 4,
    "predator": 5,
    "diamondhead": 6,
    "yellowboss": 7,
    "dummy": 8,
}

ITEM_KINDS = {"none": 0, "shield": 1, "life": 2, "ammo": 3}


def entity_type_id(obj):
    name = type(obj).__name__.lower()
    for key, value in ENTITY_TYPES.items():
        if key in name:
            return value
    return ENTITY_TYPES["unknown"]


def forward_vector(angle_deg):
    """Unit vector the pet travels along at this angle (screen coords, y down)."""
    rad = math.radians(angle_deg)
    return (-math.sin(rad), -math.cos(rad))


def relative_to(pet, point):
    """(dx_norm, dy_norm, dist_norm, bearing_norm) of `point` seen from `pet`."""
    dx = point[0] - pet.x
    dy = point[1] - pet.y
    dist = math.hypot(dx, dy)

    fx, fy = forward_vector(pet.angle)
    # Signed angle between the pet's heading and the direction to the point.
    cross = fx * dy - fy * dx
    dot = fx * dx + fy * dy
    bearing = math.degrees(math.atan2(cross, dot))

    return (
        dx / SCREEN_WIDTH,
        dy / SCREEN_HEIGHT,
        dist / SCREEN_DIAG,
        bearing / 180.0,
    )


def _center(obj):
    rect = getattr(obj, "rect", None)
    if rect is not None:
        return rect.center
    x, y = getattr(obj, "x", None), getattr(obj, "y", None)
    if x is None or y is None:
        return None
    return (x, y)


class ObservationBuilder:
    """Builds one flat observation dict per frame, with a stable column order."""

    VERSION = 1

    def __init__(self, n_enemies=4, n_projectiles=4, n_items=3):
        self.n_enemies = n_enemies
        self.n_projectiles = n_projectiles
        self.n_items = n_items
        self._columns = self._build_columns()

    # ------------------------------------------------------------------ schema
    def _build_columns(self):
        cols = [
            "pet_x_n", "pet_y_n", "pet_sin", "pet_cos",
            "pet_health_n", "pet_shield_bar_n", "pet_shield_active",
            "pet_laser_bar_n", "pet_laser_active", "pet_bullets_n",
            "goal_present", "goal_dx", "goal_dy", "goal_dist", "goal_bearing",
            "player_present", "player_dx", "player_dy", "player_dist", "player_bearing",
        ]
        for i in range(self.n_enemies):
            cols += ["e%d_present" % i, "e%d_dx" % i, "e%d_dy" % i,
                     "e%d_dist" % i, "e%d_bearing" % i,
                     "e%d_health_n" % i, "e%d_type" % i]
        for i in range(self.n_projectiles):
            cols += ["p%d_present" % i, "p%d_dx" % i, "p%d_dy" % i,
                     "p%d_dist" % i, "p%d_bearing" % i]
        for i in range(self.n_items):
            cols += ["g%d_present" % i, "g%d_dx" % i, "g%d_dy" % i,
                     "g%d_dist" % i, "g%d_bearing" % i, "g%d_kind" % i]
        return cols

    @property
    def columns(self):
        return list(self._columns)

    @property
    def schema(self):
        return {
            "version": self.VERSION,
            "n_enemies": self.n_enemies,
            "n_projectiles": self.n_projectiles,
            "n_items": self.n_items,
            "columns": self.columns,
            "entity_types": ENTITY_TYPES,
            "item_kinds": ITEM_KINDS,
        }

    # ------------------------------------------------------------------- build
    def build(self, world, goal_point=None):
        pet = world.pet
        obs = OrderedDict((name, 0.0) for name in self._columns)

        rad = math.radians(pet.angle)
        obs["pet_x_n"] = pet.x / SCREEN_WIDTH
        obs["pet_y_n"] = pet.y / SCREEN_HEIGHT
        obs["pet_sin"] = math.sin(rad)
        obs["pet_cos"] = math.cos(rad)
        obs["pet_health_n"] = pet.health / 100.0
        obs["pet_shield_bar_n"] = pet.shield_bar / float(pet.shield_bar_full)
        obs["pet_shield_active"] = 1.0 if pet.shield_active else 0.0
        obs["pet_laser_bar_n"] = pet.laser_bar / float(pet.laser_bar_full)
        obs["pet_laser_active"] = 1.0 if pet.laser_active else 0.0
        obs["pet_bullets_n"] = len(pet.bullets) / 20.0

        if goal_point is not None:
            dx, dy, dist, bearing = relative_to(pet, goal_point)
            obs["goal_present"] = 1.0
            obs["goal_dx"], obs["goal_dy"] = dx, dy
            obs["goal_dist"], obs["goal_bearing"] = dist, bearing

        if world.player is not None:
            center = _center(world.player)
            if center is not None:
                dx, dy, dist, bearing = relative_to(pet, center)
                obs["player_present"] = 1.0
                obs["player_dx"], obs["player_dy"] = dx, dy
                obs["player_dist"], obs["player_bearing"] = dist, bearing

        self._fill_enemies(obs, pet, world.enemies())
        self._fill_projectiles(obs, pet, world.hostile_projectiles())
        self._fill_items(obs, pet, world.items())
        return obs

    def _nearest(self, pet, objs, limit):
        scored = []
        for obj in objs:
            center = _center(obj)
            if center is None:
                continue
            scored.append((math.hypot(center[0] - pet.x, center[1] - pet.y), center, obj))
        scored.sort(key=lambda s: s[0])
        return scored[:limit]

    def _fill_enemies(self, obs, pet, enemies):
        for i, (_, center, enemy) in enumerate(self._nearest(pet, enemies, self.n_enemies)):
            dx, dy, dist, bearing = relative_to(pet, center)
            obs["e%d_present" % i] = 1.0
            obs["e%d_dx" % i], obs["e%d_dy" % i] = dx, dy
            obs["e%d_dist" % i], obs["e%d_bearing" % i] = dist, bearing
            obs["e%d_health_n" % i] = getattr(enemy, "health", 0) / 100.0
            obs["e%d_type" % i] = float(entity_type_id(enemy))

    def _fill_projectiles(self, obs, pet, projectiles):
        for i, (_, center, _obj) in enumerate(self._nearest(pet, projectiles, self.n_projectiles)):
            dx, dy, dist, bearing = relative_to(pet, center)
            obs["p%d_present" % i] = 1.0
            obs["p%d_dx" % i], obs["p%d_dy" % i] = dx, dy
            obs["p%d_dist" % i], obs["p%d_bearing" % i] = dist, bearing

    def _fill_items(self, obs, pet, items):
        for i, (_, center, item) in enumerate(self._nearest(pet, items, self.n_items)):
            dx, dy, dist, bearing = relative_to(pet, center)
            kind = type(item).__name__.lower()
            kind_id = ITEM_KINDS.get(
                "shield" if "shield" in kind else
                "life" if "life" in kind else
                "ammo" if "ammun" in kind else "none", 0)
            obs["g%d_present" % i] = 1.0
            obs["g%d_dx" % i], obs["g%d_dy" % i] = dx, dy
            obs["g%d_dist" % i], obs["g%d_bearing" % i] = dist, bearing
            obs["g%d_kind" % i] = float(kind_id)
