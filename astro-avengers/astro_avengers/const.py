import pygame
import os
from glob import glob

SCREEN_WIDTH = 1000
SCREEN_HEIGHT = 760
TOTAL_SCREEN_WIDTH = 1200
GAME_SCREEN_WIDTH = 1000
HUD_WIDTH = 200


PACKAGE_DIR = os.path.dirname(os.path.abspath(__file__))
ASSETS_DIR = os.path.join(PACKAGE_DIR, "assets")


def asset(*parts):
    """Resolve an asset path relative to this package, independent of CWD."""
    return os.path.join(ASSETS_DIR, *parts)


def scale_image(path, factor=0.3):
    image = pygame.image.load(path)
    new_width = int(image.get_width() * factor)  # Scale to 50% of original width
    new_height = int(image.get_height() * factor)  # Scale to 50% of original height
    return pygame.transform.scale(image, (new_width, new_height))


PLAYER_IMAGE = scale_image(asset("Player_1", "ship_2.png"), 0.25)
PET_IMAGE = asset("Player_1", "ship_1.png")
PET_IMAGE_2 = asset("Player_1", "enemy_2.png")

ENEMY_FLIGHT_IMAGE = scale_image(asset("enemy_1", "Turret09.png"), 1.0)
DECEPTICON_IMAGE = scale_image(asset("enemy_1", "eship1.png"), 0.3)
DOUBLER_IMAGE = scale_image(asset("enemy_1", "Turret07.png"), 0.9)

PREDATOR = scale_image(asset("enemy_1", "predator.png"), 0.4)
DIAMOND_HEAD = scale_image(asset("enemy_1", "diamond_head.png"), 0.5)
LASERER = scale_image(asset("enemy_1", "laserer.png"), 0.5)
FX100 = scale_image(asset("enemy_1", "fx100.png"), 0.3)
STR = scale_image(asset("enemy_1", "str.png"), 0.5)

SCRAPPER_IMAGE = scale_image(asset("colony", "B13.png"), 0.3)

BULLET_IMAGE = scale_image(asset("bullet", "basicBullet.png"),1.3)
DOUBLE_BULLET_IMAGE = pygame.image.load(asset("bullet", "bullets_golden.png"))
MISSILE_IMAGE = pygame.image.load(asset("bullet", "P05.png"))
ARC_MISSILE_IMAGE = pygame.image.load(asset("bullet", "P03.png"))
HOMING_MISSILE_IMAGE = pygame.image.load(asset("bullet", "missile.png"))
NUCLEAR_MISSILE_IMAGE = pygame.image.load(asset("bullet", "nuclear_bomb.png"))
BLUE_BULLET_IMAGE = pygame.image.load(asset("bullet", "bule_bullet.png"))
GOLDEN_BULLET_IMAGE = pygame.image.load(asset("bullet", "game.png"))
ICE_BULLET = pygame.image.load(asset("bullet", "ice.png"))
ANIMATED_BULLET_IMAGES = [pygame.image.load(asset("bullet", "a1.png")),
                        pygame.image.load(asset("bullet", "a2.png")),
                        pygame.image.load(asset("bullet", "a3.png"))]

PREDATOR_BULLET_IMAGES = [pygame.image.load(asset("bullet", "p1.png")),
                        pygame.image.load(asset("bullet", "p2.png")),
                        pygame.image.load(asset("bullet", "p3.png")),
                        pygame.image.load(asset("bullet", "p4.png"))]

SHIELD_IMAGE = pygame.image.load(asset("GLA", "shield.png"))
LIFE_IMAGE = pygame.image.load(asset("GLA", "gasoline.png"))
AMMUNITION_IMAGE = pygame.image.load(asset("GLA", "ammunition.png"))


HUD_WIDTH = 200  # Width of the HUD section

# Colors
BLACK = (0, 0, 0)
LIGHT_GRAY = (220, 220, 220)
YELLOW = (192, 230, 28)
LASER_COLOR = (232, 81, 94)
ICE_LASER_COLOR = (160, 151, 219)
YELLOW_LASER = (217, 120, 17)
PREDATOR_LASER = (178, 242, 247)

LIST_OF_EXPLOSION_IMAGE = [pygame.image.load(i) for i in sorted(glob(asset("explosion", "*")))]


WAVE_COLOR = (179, 131, 2)

LEFT_SEGMENT = pygame.Rect(0, 0, SCREEN_WIDTH // 3, SCREEN_HEIGHT-100)
CENTER_SEGMENT = pygame.Rect(SCREEN_WIDTH // 3, 0, SCREEN_WIDTH // 3, SCREEN_HEIGHT-100)
RIGHT_SEGMENT = pygame.Rect(2 * SCREEN_WIDTH // 3, 0, SCREEN_WIDTH // 3, SCREEN_HEIGHT-100)

SEGMENTS = [LEFT_SEGMENT, CENTER_SEGMENT, RIGHT_SEGMENT]