"""
Natural-language command bank.

Every task has a canonical id (what the dataset is keyed on) and a set of
paraphrases (what the human actually sees and what gets stored as the command
string). Sampling a different phrasing per episode is deliberate: if every
"go forward" demonstration carries the identical string, the language encoder
degenerates into a lookup table and breaks the first time the command is
reworded at test time.

Phase-2 commands are conversational ("I'm moving forward", "cover me"), so the
phrasing spread matters more there, not less.
"""

import random

PARAPHRASES = {
    # ---------------------------------------------------------- navigation
    "go_forward": [
        "go forward", "move forward", "advance", "push forward",
        "head up", "move ahead", "go up",
    ],
    "come_back": [
        "come back", "return to me", "come back here", "fall back",
        "get back", "return to base", "come home",
    ],
    "go_left": [
        "go left", "move left", "head to the left", "take the left side",
        "move to the left", "swing left",
    ],
    "go_right": [
        "go right", "move right", "head to the right", "take the right side",
        "move to the right", "swing right",
    ],
    "goto_point": [
        "go to the marker", "move to the marked spot", "get to the waypoint",
        "head to that point", "reach the marker",
    ],
    # ---------------------------------------------------------------- aim
    "face_target": [
        "face the target", "turn to the target", "aim at it",
        "point at the target", "look at the target", "line up on it",
    ],
    # -------------------------------------------------------------- catch
    "catch_shield": [
        "catch the shield", "grab the shield", "pick up the shield",
        "collect the shields", "get the shield pickup",
    ],
    "catch_life": [
        "catch the life", "grab the health", "pick up the health",
        "collect the life pickup", "get the fuel",
    ],
    "catch_ammo": [
        "catch the ammo", "grab the ammunition", "pick up the ammo",
        "collect the ammunition", "get the ammo",
    ],
    "catch_any": [
        "catch the drops", "collect the pickups", "grab whatever falls",
        "pick up the supplies", "catch the items",
    ],
    # ------------------------------------------------------------ weapons
    "shoot_target": [
        "shoot it", "open fire", "fire at the target", "shoot the target",
        "take it down with bullets", "attack it",
    ],
    "laser_target": [
        "use the laser", "burn it with the laser", "fire the laser",
        "laser the target", "cut it down with the laser",
    ],
    "raise_shield": [
        "shield up", "raise the shield", "put the shield up",
        "turn on the shield", "defend yourself", "guard",
    ],
    # ---------------------------------------------------------- formation
    "stay_with_me": [
        "stay with me", "stay close", "follow me", "keep up",
        "stick with me", "stay by my side",
    ],
    # ------------------------------------------------------------- freeform
    "freestyle": ["free play"],
}


def sample(canonical, rng=None):
    """Pick one phrasing for a canonical command id."""
    rng = rng or random
    options = PARAPHRASES.get(canonical)
    if not options:
        return canonical.replace("_", " ")
    return rng.choice(options)


def match(text):
    """
    Best-effort reverse lookup: free text -> canonical id.

    Used when a human types their own command instead of performing a prompted
    one. Returns None when nothing matches, so the caller can decide whether to
    store it as an unlabelled command.
    """
    low = (text or "").strip().lower()
    if not low:
        return None

    best, best_len = None, 0
    for canonical, options in PARAPHRASES.items():
        for phrase in options:
            if phrase in low and len(phrase) > best_len:
                best, best_len = canonical, len(phrase)
    if best:
        return best

    # keyword fallback for phrasings not in the bank
    if "shield" in low and ("catch" in low or "grab" in low or "collect" in low):
        return "catch_shield"
    if "ammo" in low or "ammunition" in low:
        return "catch_ammo"
    if "life" in low or "health" in low:
        return "catch_life"
    if "laser" in low:
        return "laser_target"
    if "shoot" in low or "fire" in low:
        return "shoot_target"
    if "back" in low:
        return "come_back"
    if "forward" in low or "ahead" in low:
        return "go_forward"
    if "left" in low:
        return "go_left"
    if "right" in low:
        return "go_right"
    return None


def all_canonical():
    return sorted(PARAPHRASES)
