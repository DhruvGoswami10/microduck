#!/usr/bin/env python3
"""OUR DUCK control patch (2026-12-08, per Dhruv) for robotd 0.15.1: smooth stops + heading hold.

One owner each, duck-side, in the command step every client goes through (pad, web page, agents):
- `[control] stop_decel` (m/s^2) and `yaw_stop_decel` (rad/s^2): when a command SLOWS DOWN, the
  smoothed command may not drop faster than this. Speeding up and steering keep the stock EMA
  (`cmd_alpha`). 0 = off = stock behaviour.
- `[control] heading_hold_gain` (1/s), `heading_hold_max` (rad/s), `heading_hold_delay_s` (s): while
  the operator asks for no turn but some travel, lock the heading robotd's own odometry reports after
  `delay` and add a turn of `-gain x error`, capped at `max`. Any turn request, a stop, or a fall
  releases the lock. 0 gain = off. (Sim, 1 Dec: gain 2 / max 0.5 cut a 67 cm drift to 4 cm.)
Code defaults keep stock behaviour; our robotd.toml turns them on.

Usage: apply_control_patch.py FIRMWARE_DIR      (idempotent)
"""
import sys
from pathlib import Path

root = Path(sys.argv[1])


def patch(path: Path, pairs, marker="OUR DUCK control patch"):
    src = path.read_text()
    if marker in src:
        print(f"{path.name}: already patched")
        return
    for old, new in pairs:
        if src.count(old) != 1:
            raise SystemExit(f"{path}: anchor not found exactly once: {old[:70]!r}")
        src = src.replace(old, new)
    path.write_text(src)
    print(f"{path.name}: patched")


patch(root / "robotd-params/src/lib.rs", [
    ("""    pub head_alpha: f64,
    /// Whether the state stream carries measured joint velocity and load""",
     """    pub head_alpha: f64,
    /// OUR DUCK control patch (2026-12-08, per Dhruv). Largest drop of the smoothed vx/vy command
    /// per second when the request slows down, m/s^2. 0 = off (stock EMA only).
    pub stop_decel: f64,
    /// Same for the turn command, rad/s^2. 0 = off.
    pub yaw_stop_decel: f64,
    /// Heading hold while driving straight: turn command = -gain x heading error (1/s). 0 = off.
    pub heading_hold_gain: f64,
    /// Cap on the heading-hold turn command, rad/s.
    pub heading_hold_max: f64,
    /// How long a straight request must last before the heading is locked, s.
    pub heading_hold_delay_s: f64,
    /// Whether the state stream carries measured joint velocity and load"""),
    ("""            cmd_alpha: 0.2,
            head_alpha: 0.2,
            publish_velocity_and_load: true,""",
     """            cmd_alpha: 0.2,
            head_alpha: 0.2,
            stop_decel: 0.0,
            yaw_stop_decel: 0.0,
            heading_hold_gain: 0.0,
            heading_hold_max: 0.5,
            heading_hold_delay_s: 0.3,
            publish_velocity_and_load: true,"""),
])

patch(root / "robotd/src/main.rs", [
    ("""    let mut twist_ema = [0.0f64; 3];
""",
     """    let mut twist_ema = [0.0f64; 3];
    // OUR DUCK control patch (2026-12-08, per Dhruv): smooth stops + heading hold (see params).
    let stop_decel = params.control.stop_decel.max(0.0);
    let yaw_stop_decel = params.control.yaw_stop_decel.max(0.0);
    let heading_gain = params.control.heading_hold_gain.max(0.0);
    let heading_max = params.control.heading_hold_max.abs();
    let heading_delay = params.control.heading_hold_delay_s.max(0.0);
    let mut straight_for = 0.0f64;
    let mut heading_lock: Option<f64> = None;
"""),
    ("""        let twist_target = if in_limp_fall { [0.0; 3] } else { gated.twist };
""",
     """        let mut twist_target = if in_limp_fall { [0.0; 3] } else { gated.twist };
        // OUR DUCK: heading hold. A no-turn request that travels is "go straight": lock the
        // odometry heading after `heading_delay` and steer back to it. Anything else releases it.
        let straight = twist_target[2].abs() < 1e-3
            && (twist_target[0].abs() > 0.02 || twist_target[1].abs() > 0.02);
        if heading_gain > 0.0 && straight && !in_limp_fall {
            straight_for += dt;
            if straight_for >= heading_delay {
                let yaw = odometry.yaw();
                let lock = *heading_lock.get_or_insert(yaw);
                let error = (yaw - lock).sin().atan2((yaw - lock).cos());
                twist_target[2] = (-heading_gain * error).clamp(-heading_max, heading_max);
            }
        } else {
            straight_for = 0.0;
            heading_lock = None;
        }
"""),
    ("""        for (ema, target) in twist_ema.iter_mut().zip(twist_target) {
            slew(ema, target, cmd_alpha);
        }
""",
     """        for (axis, (ema, target)) in twist_ema.iter_mut().zip(twist_target).enumerate() {
            let before = *ema;
            slew(ema, target, cmd_alpha);
            // OUR DUCK: a slowing command may not drop faster than the decel limit.
            let limit = if axis < 2 { stop_decel } else { yaw_stop_decel };
            if limit > 0.0 && target.abs() < before.abs() {
                let max_step = limit * dt;
                let step = *ema - before;
                if step.abs() > max_step {
                    *ema = before + max_step * step.signum();
                }
            }
        }
"""),
])
