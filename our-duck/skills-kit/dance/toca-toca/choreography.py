"""A short dance for the 126 BPM Toca Toca hook."""

import math

BPM = 126
BEAT_S = 60 / BPM
BEATS = 24
DURATION_S = BEATS * BEAT_S
SHUFFLE_SPEED_M_S = 0.16
SHUFFLES = ((0.5, 1), (4.5, -1), (8.5, 1), (12.5, -1))


def pulse(position, width):
    if not 0 < position < width:
        return 0.0
    return math.sin(math.pi * position / width) ** 2


def sample(elapsed_s):
    """Return the same motion inputs for the twin and the live controller."""
    if not 0 < elapsed_s < DURATION_S:
        return {"move": (0.0, 0.0, 0.0), "head": (0.0, 0.0, 0.0, 0.0), "mouth": 0.0}
    beat = elapsed_s / BEAT_S

    # Short forward-and-back steps with a pause between them.
    shuffle = 0.0
    for offset, direction in SHUFFLES:
        step = beat - offset
        if 0 < step < 2.5:
            shuffle = direction * min(1.0, step / 0.55, (2.5 - step) / 0.55)
            break

    level = min(1.0, beat / 0.65, (BEATS - beat) / 1.5)
    sway = math.sin(math.pi * beat / 2)
    nod = math.sin(2 * math.pi * beat)
    # On the repeated replies, alternate the direction of the head accent.
    accent = (-1) ** int(beat) * pulse(beat % 1, 0.78) if 8 <= beat < 19 else 0.0
    chatter = pulse((beat * 2) % 1, 0.68) if 8 <= beat < 19 else pulse(beat % 1, 0.52)
    head = (0.03 * level * nod, 0.13 * level * nod,
            level * (0.10 * sway + 0.15 * accent), -0.11 * level * sway)
    return {"move": (SHUFFLE_SPEED_M_S * shuffle, 0.0, 0.0),
            "head": head, "mouth": round(0.62 * level * chatter, 3)}
