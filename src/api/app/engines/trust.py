"""NPC trust bounds. Kept free of imports so the trust table model can use them without pulling
in the Story Engine (and, through it, the content schema), which would make an import cycle."""

TRUST_MIN = 0
TRUST_MAX = 100


# Where an NPC's trust turns into a closer relationship. The AI is told the same level the
# dashboard shows, so what the NPC says and what the player sees agree.
FRIEND_TRUST = 30
ACQUAINTANCE_TRUST = 10


def clamp_trust(value: int) -> int:
    return max(TRUST_MIN, min(TRUST_MAX, value))


def trust_level(trust: int) -> str:
    """"friend", "acquaintance" or "new" (has only just met the player)."""
    if trust >= FRIEND_TRUST:
        return "friend"
    if trust >= ACQUAINTANCE_TRUST:
        return "acquaintance"
    return "new"
