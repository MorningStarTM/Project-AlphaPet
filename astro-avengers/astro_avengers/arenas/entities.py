"""
Arena-only entities.

These exist so a task can be set up deterministically without dragging in the
full game: `EnemyManager` is timeline-driven and global, which is the opposite
of what a controlled trial needs.

`ScriptedPlayer` matters for the research objective specifically: half the
phase-2 commands are stated relative to the human ("I'm moving forward",
"cover me"), and there is no player in the arena otherwise, so those commands
could not even be expressed.
"""

import math

import pygame

from astro_avengers.const import (
    PLAYER_IMAGE, SCREEN_WIDTH, SCREEN_HEIGHT, DOUBLER_IMAGE,
)


class DummyTarget:
    """
    A still, harmless target with health, a rect and a mask.

    `NewPet.check_laser_collision` requires exactly those three attributes and
    removes the object from the list it was handed, so a dummy is a drop-in
    stand-in for an enemy in the weapon and aiming tasks -- without any of the
    enemy AI that would make a primitive-skill trial non-reproducible.
    """

    def __init__(self, x, y, health=100, scale=1.0):
        image = DOUBLER_IMAGE
        if scale != 1.0:
            image = pygame.transform.scale(
                image,
                (max(1, int(image.get_width() * scale)),
                 max(1, int(image.get_height() * scale))),
            )
        self.image = image
        self.rect = self.image.get_rect(center=(int(x), int(y)))
        self.mask = pygame.mask.from_surface(self.image)
        self.x, self.y = float(x), float(y)
        self.health = health
        self.max_health = health
        self.bullets = []  # kept so projectile scans can treat it like an enemy

    @property
    def is_dead(self):
        return self.health <= 0

    def update(self):
        pass

    def draw(self, win):
        win.blit(self.image, self.rect.topleft)
        if self.max_health:
            width, height = 50, 5
            x = self.rect.centerx - width // 2
            y = self.rect.top - 10
            pygame.draw.rect(win, (60, 60, 60), (x, y, width, height))
            frac = max(0.0, self.health / float(self.max_health))
            pygame.draw.rect(win, (120, 220, 120), (x, y, int(width * frac), height))


class ScriptedPlayer:
    """
    A stand-in for the human ship, driven by a fixed behaviour rather than keys.

    Exposes `.rect`, `.health` and `.pet` so the real enemy classes can target
    it unchanged when phase-2 arenas start spawning them.
    """

    BEHAVIOURS = ("hold", "advance", "retreat", "strafe", "patrol")

    def __init__(self, pet=None, behaviour="hold", speed=2.0, start=None):
        self.image = PLAYER_IMAGE
        self.rect = self.image.get_rect()
        self.rect.center = start or (SCREEN_WIDTH // 2, SCREEN_HEIGHT - 60)
        self.x, self.y = float(self.rect.centerx), float(self.rect.centery)
        self.speed = speed
        self.behaviour = behaviour
        self.health = 100
        self.pet = pet          # enemy code reads player.pet
        self.bullets = []
        self.missiles = []
        self._t = 0
        self._dir = 1

    def update(self):
        self._t += 1
        if self.behaviour == "advance":
            self.y -= self.speed
        elif self.behaviour == "retreat":
            self.y += self.speed
        elif self.behaviour == "strafe":
            self.x += self.speed * self._dir
            if not (80 < self.x < SCREEN_WIDTH - 80):
                self._dir *= -1
        elif self.behaviour == "patrol":
            self.x += self.speed * self._dir
            self.y -= math.sin(self._t / 40.0) * self.speed * 0.5
            if not (80 < self.x < SCREEN_WIDTH - 80):
                self._dir *= -1

        self.x = max(30.0, min(SCREEN_WIDTH - 30.0, self.x))
        self.y = max(30.0, min(SCREEN_HEIGHT - 30.0, self.y))
        self.rect.center = (int(self.x), int(self.y))

    def draw(self, win):
        win.blit(self.image, self.rect.topleft)


class Marker:
    """A drawn-only goal indicator (waypoint, rally point, cover zone)."""

    def __init__(self, x, y, radius=45, color=(90, 200, 255), label=""):
        self.x, self.y = float(x), float(y)
        self.radius = radius
        self.color = color
        self.label = label

    @property
    def pos(self):
        return (self.x, self.y)

    def contains(self, point):
        return math.hypot(point[0] - self.x, point[1] - self.y) <= self.radius

    def draw(self, win, font=None):
        pygame.draw.circle(win, self.color, (int(self.x), int(self.y)), self.radius, 2)
        pygame.draw.circle(win, self.color, (int(self.x), int(self.y)), 3)
        if self.label and font is not None:
            surf = font.render(self.label, True, self.color)
            win.blit(surf, (int(self.x) - surf.get_width() // 2,
                            int(self.y) - self.radius - 20))
