#!/usr/bin/env python3
"""Export the duck's ORIENTATION kinematics from the MJCF for the app's level check (added 2026-12-08 per Dhruv).

The level check (app/duckhub/level.py) needs only rotations: trunk -> each sole and trunk -> IMU site, for given
joint angles. So per body: parent, quat (in the parent frame), hinge joints (name, axis). Passive (backlash)
joints are written but held at 0, like the designer's sim_home_tilt.py. Pure data; the app needs no mujoco.

    export_kinematics.py SCENE.xml OUT.json
"""
import json
import sys

import mujoco

m = mujoco.MjModel.from_xml_path(sys.argv[1])
bodies = []
for b in range(m.nbody):
    joints = []
    for j in range(m.body_jntadr[b], m.body_jntadr[b] + m.body_jntnum[b]):
        if j < 0:
            continue
        if m.jnt_type[j] == mujoco.mjtJoint.mjJNT_HINGE:
            joints.append({"name": m.joint(j).name, "axis": [float(v) for v in m.jnt_axis[j]]})
        elif m.jnt_type[j] != mujoco.mjtJoint.mjJNT_FREE:
            raise SystemExit(f"unsupported joint type on {m.joint(j).name}")
    bodies.append({"name": m.body(b).name, "parent": int(m.body_parentid[b]),
                   "quat": [float(v) for v in m.body_quat[b]], "joints": joints})
site = m.site("imu")
k = m.key("STAND")
stand = {m.joint(j).name: float(k.qpos[m.jnt_qposadr[j]]) for j in range(m.njnt)
         if m.jnt_type[j] == mujoco.mjtJoint.mjJNT_HINGE}
feet = [b["name"] for b in bodies if "foot" in b["name"].lower()] or [b["name"] for b in bodies if "ankle" in b["name"].lower()]
out = {"source": sys.argv[1].rsplit("/", 1)[-1], "note": "orientation-only kinematics; exported 2026-12-08 per Dhruv",
       "bodies": bodies, "imu_site": {"body": int(site.bodyid[0]), "quat": [float(v) for v in m.site_quat[site.id]]},
       "feet": feet, "stand_joints": stand, "stand_trunk_quat": [float(v) for v in k.qpos[3:7]]}
json.dump(out, open(sys.argv[2], "w"), indent=1)
print(f"wrote {sys.argv[2]}: {len(bodies)} bodies, feet {feet}, imu on body {bodies[out['imu_site']['body']]['name']}")
