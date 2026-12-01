#Gaurd Life Ammunation
from astro_avengers.const import *
import random
from astro_avengers.player import Player
from astro_avengers.pet import NewPet


class Shield:
    def __init__(self):
        self.image = SHIELD_IMAGE
        self.rect = self.image.get_rect()
        self.rect.x = random.randint(0, SCREEN_WIDTH - self.rect.width)
        self.rect.y = random.randint(-100, -40)
        self.speed = 2
    
    def update(self):
        self.rect.y += self.speed
    
    def draw(self, screen):
        screen.blit(self.image, self.rect)
    
    def reset_position(self):
        self.rect.x = random.randint(0, SCREEN_WIDTH - self.rect.width)
        self.rect.y = random.randint(-100, -40)




class Life:
    def __init__(self):
        self.image = LIFE_IMAGE
        self.rect = self.image.get_rect()
        self.rect.x = random.randint(0, SCREEN_WIDTH - self.rect.width)
        self.rect.y = random.randint(-100, -40)
        self.speed = 2
    
    def update(self):
        self.rect.y += self.speed
    
    def draw(self, screen):
        screen.blit(self.image, self.rect)
    
    def reset_position(self):
        self.rect.x = random.randint(0, SCREEN_WIDTH - self.rect.width)
        self.rect.y = random.randint(-100, -40)


class Ammunition:
    def __init__(self):
        self.image = AMMUNITION_IMAGE
        self.rect = self.image.get_rect()
        self.rect.x = random.randint(0, SCREEN_WIDTH - self.rect.width)
        self.rect.y = random.randint(-100, -40)
        self.speed = 2
    
    def update(self):
        self.rect.y += self.speed
    
    def draw(self, screen):
        screen.blit(self.image, self.rect)
    
    def reset_position(self):
        self.rect.x = random.randint(0, SCREEN_WIDTH - self.rect.width)
        self.rect.y = random.randint(-100, -40)




def check_gla_collisions(player:Player, pet:NewPet, shields, lives, ammunitions):
    # Iterate over copies: removing from the list being iterated skips items.
    for shield in shields[:]:
        if player.rect.colliderect(shield.rect) or pet.rect.colliderect(shield.rect):
            player.shield = 400
            shields.remove(shield)

    for life in lives[:]:
        if player.rect.colliderect(life.rect) or pet.rect.colliderect(life.rect):
            if player.health >= 100 and pet.health >= 100:
                continue  # nothing to heal, leave the pickup on the field
            player.health = min(player.health + 20, 100)
            pet.health = min(pet.health + 5, 100)
            lives.remove(life)

    for ammunition in ammunitions[:]:
        if player.rect.colliderect(ammunition.rect) or pet.rect.colliderect(ammunition.rect):
            player.missile_count += 5
            ammunitions.remove(ammunition)
