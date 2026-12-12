"""Stop ramp: ease a walking command down instead of snapping it to zero.
ours 2026-12-11 per Dhruv. Pure arithmetic: no robotd, no threads, no clock of its own.

Why. His duck steps back after a stop (7 Dec floor logs: 9 of 23 stops). In the twin on 8 Dec, slowing the
command at 0.6 m/s^2 instead of cutting it cut the step-backs from 5 to 2-3 of 23. That test changed robotd,
and his duck runs the designer's newer closed robotd build, so it could not be shipped. Shaping the command on
the SENDING side needs no firmware change: the sender keeps sending robot.move with a falling speed, then zero.

Rule. Only a DROP in speed is limited. Speeding up and changing direction pass straight through.
  - forward/sideways speed is one vector: its length may fall by at most `decel` (m/s^2) x dt per tick, and while
    it is being held back it keeps the direction it had (or the new target's direction when that is not zero);
  - turn rate may fall by at most `yaw_decel` (rad/s^2) x dt per tick; a flip of sign passes straight through.

What this is NOT: a safety stop. Go limp, the Stop button, a lost page and robotd's own 500 ms deadman must
never wait for a ramp. The caller sends those at once and calls reset().
"""
import math

DECEL = 0.6          # m/s^2: 0.3 m/s to zero in 0.5 s (the value tested in the twin on 8 Dec)
YAW_DECEL = 3.0      # rad/s^2: 1.0 rad/s to zero in 0.33 s (chosen 11 Dec, not tuned on the duck)
EPS = 1e-9


def _limit_scalar(prev, target, drop):
    """Turn rate: hold back only when it shrinks toward zero on the same side."""
    if abs(prev) <= EPS or prev * target < 0:
        return target                        # starting, or flipping side: straight through
    if abs(target) >= abs(prev) - drop:
        return target                        # speeding up, or slowing gently enough
    return math.copysign(abs(prev) - drop, prev)


def _limit_vector(prev, target, drop):
    """(vx, vy): hold back only the loss of speed, never the gain."""
    p = math.hypot(prev[0], prev[1])
    t = math.hypot(target[0], target[1])
    if p <= EPS or t >= p - drop:
        return float(target[0]), float(target[1])
    keep = p - drop                          # the speed we still send this tick (> t >= 0)
    if t > EPS:                              # slower in a new direction: take the new direction now
        return target[0] / t * keep, target[1] / t * keep
    return prev[0] / p * keep, prev[1] / p * keep


class StopRamp:
    """Feed it the command you WANT every tick; send what step() returns."""

    def __init__(self, decel=DECEL, yaw_decel=YAW_DECEL):
        if not (decel > 0 and yaw_decel > 0):
            raise ValueError("decel and yaw_decel must be above zero")
        self.decel = float(decel)
        self.yaw_decel = float(yaw_decel)
        self.sent = (0.0, 0.0, 0.0)

    def reset(self):
        """A hard stop happened (go limp, Stop, deadman, lost page): forget the motion, ramp nothing."""
        self.sent = (0.0, 0.0, 0.0)

    def step(self, target, dt):
        """One tick of `dt` seconds. `target` = (vx, vy, vyaw) wanted now. Returns the command to send."""
        if not dt > 0:
            raise ValueError("dt must be above zero")
        vx, vy = _limit_vector(self.sent[:2], target[:2], self.decel * dt)
        wz = _limit_scalar(self.sent[2], float(target[2]), self.yaw_decel * dt)
        out = tuple(0.0 if abs(v) < 1e-6 else float(v) for v in (vx, vy, wz))
        self.sent = out
        return out

    def easing(self, target):
        """True while what was last sent is still above the wanted command (a ramp is in progress)."""
        return any(abs(s - float(t)) > 1e-6 for s, t in zip(self.sent, target))

    def time_to_stop(self):
        """Seconds until a stop from what was last sent reaches zero."""
        return max(math.hypot(self.sent[0], self.sent[1]) / self.decel, abs(self.sent[2]) / self.yaw_decel)
