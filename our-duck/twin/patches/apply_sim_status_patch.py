#!/usr/bin/env python3
"""TWIN PATCH (2026-12-08, per Dhruv) for robotd 0.15.1 (kissqy R17 HD-1910) duck-control/src/sim.rs.

The HD-1910 build only starts the walk after a guard that reads the Feetech bus's own flags
(all joints fresh, IMU mount verified, torque confirmed). A simulated body has no Feetech bus, so
RemoteIo reported nothing and the walk could never start in the twin. This makes RemoteIo report
what the simulator does know. Sim-only: no robot ever uses RemoteIo. No control maths touched.
Usage: apply_sim_status_patch.py path/to/duck-control/src/sim.rs   (idempotent)
"""
import sys

path = sys.argv[1]
src = open(path).read()
if "TWIN PATCH" in src:
    print("already patched"); sys.exit(0)

def sub(old, new):
    global src
    if src.count(old) != 1:
        raise SystemExit(f"anchor not found exactly once: {old[:60]!r}")
    src = src.replace(old, new)

sub("""    load_reported: bool,
}

struct Link {""", """    load_reported: bool,
    /// TWIN PATCH: torque as the simulator last acknowledged it.
    torque_on: bool,
}

struct Link {""")
sub("""            complained: false,
            load_reported: false,
        }
    }""", """            complained: false,
            load_reported: false,
            torque_on: false,
        }
    }""")
sub("""    fn set_torque(&mut self, on: bool) -> Result<()> {
        let ack: Ack = self.call(&Request::Torque { on })?;
        acked(ack, if on { "torque on" } else { "torque off" })
    }""", """    fn set_torque(&mut self, on: bool) -> Result<()> {
        let ack: Ack = self.call(&Request::Torque { on })?;
        let result = acked(ack, if on { "torque on" } else { "torque off" });
        if result.is_ok() {
            self.torque_on = on;
        }
        result
    }

    // TWIN PATCH (2026-12-08, per Dhruv): the HD-1910 R17 build gates the walk on the Feetech
    // bus's own freshness / torque flags, which a simulated body cannot carry. Report what the
    // simulator knows instead: joints fresh while the link is up, IMU mount verified and ready,
    // torque as last acknowledged. Sim-only; no robot reaches this impl.
    fn feetech_control_status(&self) -> Option<crate::feetech::FeetechControlStatus> {
        Some(crate::feetech::FeetechControlStatus {
            all_joints_fresh: self.link.is_some(),
            imu_mount_verified: true,
            imu_ready: true,
            torque_state_confirmed: Some(self.torque_on),
            joints_held: false,
        })
    }""")
open(path, "w").write(src)
print("patched", path)
