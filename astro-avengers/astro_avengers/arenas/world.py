"""
The arena world: everything a task can place, update and draw.

A task never touches the main loop; it mutates a World. That split is what lets
one loop serve human data collection and policy rollout without diverging.
"""

import random

import pygame

from astro_avengers.const import SCREEN_WIDTH, SCREEN_HEIGHT
from astro_avengers.pet import NewPet
from astro_avengers.timing import GLATimer


class World:
    def __init__(self, seed=None):
        self.seed = random.randrange(2 ** 31) if seed is None else int(seed)
        self.rng = random.Random(self.seed)
        # The game's own spawn points use the global `random` module, so seed it
        # too -- otherwise pickup positions would not replay from a seed.
        random.seed(self.seed)

        self.pet = NewPet()
        self.player = None
        self.gla = None
        self.targets = []       # DummyTarget
        self.hostiles = []      # real enemy objects (phase 2)
        self.markers = []
        self.frame = 0

    # ----------------------------------------------------------- composition
    def add_player(self, player):
        self.player = player
        player.pet = self.pet
        return player

    def add_gla(self, shield=120, life=90, ammo=45):
        self.gla = GLATimer()
        self.gla.spawn_interval_shield = shield
        self.gla.spawn_interval_life = life
        self.gla.spawn_interval_ammunition = ammo
        return self.gla

    def add_target(self, target):
        self.targets.append(target)
        return target

    def add_marker(self, marker):
        self.markers.append(marker)
        return marker

    # ------------------------------------------------------------- accessors
    def enemies(self):
        """Everything the pet may shoot at, dummies included."""
        return [t for t in self.targets if getattr(t, "health", 1) > 0] + list(self.hostiles)

    def items(self):
        if self.gla is None:
            return []
        return list(self.gla.shields) + list(self.gla.lives) + list(self.gla.ammunitions)

    def hostile_projectiles(self):
        projectiles = []
        for enemy in self.hostiles:
            bullets = getattr(enemy, "bullets", None)
            if isinstance(bullets, pygame.sprite.Group):
                projectiles.extend(bullets.sprites())
            elif isinstance(bullets, list):
                projectiles.extend(bullets)
            missiles = getattr(enemy, "missiles", None)
            if isinstance(missiles, list):
                projectiles.extend(missiles)
        return projectiles

    def random_point(self, margin=120):
        return (
            self.rng.randint(margin, SCREEN_WIDTH - margin),
            self.rng.randint(margin, SCREEN_HEIGHT - margin),
        )

    # ---------------------------------------------------------------- update
    def update(self):
        self.frame += 1
        self.pet.update()
        if self.player is not None:
            self.player.update()
        if self.gla is not None:
            self.gla.update()
        for target in self.targets:
            target.update()
        for enemy in list(self.hostiles):
            if hasattr(enemy, "update"):
                enemy.update()

        # dummies destroyed by pet fire leave the field
        self.targets = [t for t in self.targets if getattr(t, "health", 1) > 0]

    def draw(self, win, font=None):
        for marker in self.markers:
            marker.draw(win, font)
        if self.gla is not None:
            self.gla.draw(win)
        for target in self.targets:
            target.draw(win)
        for enemy in self.hostiles:
            if hasattr(enemy, "draw"):
                enemy.draw(win)
        if self.player is not None:
            self.player.draw(win)
        self.pet.draw(win)
