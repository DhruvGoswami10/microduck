from copy import deepcopy
from dataclasses import replace
import importlib.util
import json
import math
from pathlib import Path
import runpy
import sys

lab = Path(sys.argv[1])
ref = Path(__file__).parent / "reference"
yoga = lab / "20 Our Duck" / "skills-kit" / "yoga"
hd_src = lab / "02 Repositories" / "microduck_rl-dhruv" / "src" / "mjlab_microduck"
profile = hd_src / "robot" / "hd1910" / "1910_m6.json"
mass_table = lab / "20 Our Duck" / "twin" / "config" / "body_masses_823g.json"
masses = json.loads(mass_table.read_text())["bodies"]
delay = int(sys.argv[2])
args = sys.argv[3:]
sys.path[:0] = [str(ref / "tools"), str(ref / "microduck_rl" / "src")]

import routine_full

module_name = "mjlab_microduck.actuator.feetech_bam"
spec = importlib.util.spec_from_file_location(module_name, hd_src / "actuator" / "feetech_bam.py")
feetech = importlib.util.module_from_spec(spec)
sys.modules[module_name] = feetech
spec.loader.exec_module(feetech)
load_env_cfg = routine_full.load_env_cfg

def load_hd_env(*args, **kwargs):
    cfg = load_env_cfg(*args, **kwargs)
    robot = deepcopy(cfg.scene.entities["robot"])
    make_spec = robot.spec_fn

    def spec_with_masses():
        model = make_spec()
        found = set()
        for body in model.bodies:
            if body.name not in masses:
                continue
            mass = masses[body.name] / 1000
            ratio = mass / body.mass
            body.mass = mass
            body.inertia = [value * ratio for value in body.inertia]
            full = list(body.fullinertia)
            if all(math.isfinite(value) for value in full) and any(full):
                body.fullinertia = [value * ratio for value in full]
            found.add(body.name)
        assert found == set(masses), set(masses) - found
        return model

    from dataclasses import fields
    from mjlab_microduck.actuator.friction_dr_bam import BacklashEncoderBamActuatorCfg

    def actuator(old):
        kind = (feetech.FeetechBacklashEncoderBamActuatorCfg
                if isinstance(old, BacklashEncoderBamActuatorCfg)
                else feetech.FeetechBamActuatorCfg)
        fields_dict = {field.name: getattr(old, field.name) for field in fields(old) if field.init}
        fields_dict.update(motor_name=None, model=None, json_path=str(profile), kp_fw=5.0,
                           vin=7.85, vin_range=None, vin_drop_gain_range=(0.1, 0.1),
                           vin_min=7.0, delay_min_lag=delay, delay_max_lag=delay)
        return kind(**fields_dict)

    robot.spec_fn = spec_with_masses
    robot.articulation.actuators = tuple(actuator(old) for old in robot.articulation.actuators)
    cfg.scene.entities = {**cfg.scene.entities, "robot": robot}
    cfg.events.pop("randomize_mass_inertia", None)
    print(f"HD1910 P5, 7.85V, {delay} physics steps at {cfg.sim.mujoco.timestep} s, "
          f"{sum(masses.values()):.2f} g mass table", flush=True)
    return cfg

routine_full.load_env_cfg = load_hd_env
sys.argv = [str(yoga/"simulate_headstand.py"), str(ref), *args]
runpy.run_path(sys.argv[0], run_name="__main__")
