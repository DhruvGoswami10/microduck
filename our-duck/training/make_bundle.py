#!/usr/bin/env python3
"""Package a walk the way the duck's robotd 0.15.1 loads walks, WITH ITS OWN RUN SETTINGS.

Added 2026-12-08 per Dhruv. Replaced whole 2026-12-11 per Dhruv after a bug: the first version copied the
template's deployment-execution.json unchanged, so EVERY walk it packaged (Ley-WL's, howe12's, jerrycheng's
and our own fine-tunes) ran with the template's smoothing filter (legs 0.7, head 0.5), although all of them
were trained with no filter. The 8 Dec walk comparison therefore tested each walk with the wrong settings.

The duck's walk slot is kissqy's Training Studio bundle (policy.onnx + deployment-contract.json +
manifest.json + deployment-runtime.json + deployment-execution.json ...). robotd checks:
manifest.onnx_sha256 == sha256(policy.onnx), manifest.task == contract.task, and the runtime/execution files
name the same model sha. robotd then RUNS the walk with the three values in deployment-execution.json:
action_scale, legs_lowpass, head_lowpass (firmware control.rs:624). So those three are part of the walk,
not of the template, and this script refuses to guess them:

    make_bundle.py --onnx WALK.onnx --template POLICIES_DIR --out NEW_POLICIES_DIR \
        --action-scale 1.0 --legs-lowpass 1.0 --head-lowpass 1.0 \
        --settings-source "Ley-WL walk.metadata.json: scale1; no EMA" --note "..."

1.0 = no filter. The three settings and where they came from are REQUIRED (no defaults) and are recorded in
walk/OUR-PROVENANCE.json next to the template's old values. Copies every slot from POLICIES_DIR, replaces
walk/policy.onnx, rewrites the three hashes, and refuses an ONNX whose interface differs from the template's.
The contract file stays the template's (kissqy's): it gives robotd the layout and the servo P, it does not
describe how a foreign walk was trained.
"""
import argparse
import hashlib
import json
import shutil
from pathlib import Path

import onnx

SETTINGS = ("action_scale", "legs_lowpass", "head_lowpass")


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def io_shape(path: Path):
    g = onnx.load(str(path)).graph
    dims = lambda v: [d.dim_value for d in v.type.tensor_type.shape.dim]
    return [(i.name, dims(i)) for i in g.input], [(o.name, dims(o)) for o in g.output]


def unit_range(name):
    def parse(text):
        v = float(text)
        if not 0.0 < v <= 1.0:
            raise argparse.ArgumentTypeError(f"{name} must be above 0 and at most 1 (1 = no filter), got {text}")
        return v
    return parse


def positive(text):
    v = float(text)
    if not 0.0 < v <= 2.0:
        raise argparse.ArgumentTypeError(f"action scale must be above 0 and at most 2, got {text}")
    return v


def build(onnx_path: Path, template: Path, out: Path, action_scale: float, legs_lowpass: float,
          head_lowpass: float, settings_source: str, note: str = "") -> dict:
    """Make the bundle. Returns the provenance record that is also written to walk/OUR-PROVENANCE.json."""
    if not settings_source.strip():
        raise SystemExit("--settings-source is empty: say where the run settings come from")
    old_walk = template / "walk"
    if io_shape(onnx_path) != io_shape(old_walk / "policy.onnx"):
        raise SystemExit(f"interface differs: {io_shape(onnx_path)} vs template {io_shape(old_walk / 'policy.onnx')}")
    execution_path = old_walk / "deployment-execution.json"
    if not execution_path.exists():
        raise SystemExit(f"{execution_path} is missing: robotd would then pick the filter from the contract or "
                         "from its own defaults (control.rs:704-726), so the stated settings could not be applied")
    if out.exists():
        shutil.rmtree(out)
    shutil.copytree(template, out)
    walk = out / "walk"
    shutil.copyfile(onnx_path, walk / "policy.onnx")
    new = sha256(walk / "policy.onnx")
    old = json.loads((old_walk / "manifest.json").read_text())["onnx_sha256"]

    manifest = json.loads((walk / "manifest.json").read_text())
    manifest["onnx_sha256"] = new
    (walk / "manifest.json").write_text(json.dumps(manifest, indent=1, ensure_ascii=False))
    template_settings = {}
    for name in ("deployment-runtime.json", "deployment-execution.json"):
        p = walk / name
        if p.exists():
            d = json.loads(p.read_text())
            if d.get("model_sha256") != old:
                raise SystemExit(f"{name} names {d.get('model_sha256')}, not the template model {old}")
            d["model_sha256"] = new
            if name == "deployment-execution.json":
                template_settings = {k: d.get(k) for k in SETTINGS}
                d["action_scale"] = action_scale
                d["legs_lowpass"] = legs_lowpass
                d["head_lowpass"] = head_lowpass
            p.write_text(json.dumps(d, indent=2, ensure_ascii=False))
    record = {
        "what": "a walk in kissqy's 0.15.1 bundle format (contract unchanged, hashes recomputed, own run settings)",
        "onnx_sha256": new, "replaces_sha256": old, "source_onnx": str(onnx_path), "note": note,
        "run_settings": {"action_scale": action_scale, "legs_lowpass": legs_lowpass, "head_lowpass": head_lowpass},
        "run_settings_source": settings_source,
        "template_run_settings_not_used": template_settings,
        "made": "2026-12-11 per Dhruv, 20 Our Duck/training/make_bundle.py",
    }
    (walk / "OUR-PROVENANCE.json").write_text(json.dumps(record, indent=1, ensure_ascii=False))
    return record


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--onnx", required=True, type=Path)
    ap.add_argument("--template", required=True, type=Path)
    ap.add_argument("--out", required=True, type=Path)
    ap.add_argument("--action-scale", required=True, type=positive,
                    help="what the walk was trained with (kissqy, Ley-WL, howe12, jerrycheng: 1.0)")
    ap.add_argument("--legs-lowpass", required=True, type=unit_range("legs lowpass"),
                    help="leg target filter; 1.0 = none. The duck's stock walk file says 0.7")
    ap.add_argument("--head-lowpass", required=True, type=unit_range("head lowpass"),
                    help="head target filter; 1.0 = none. The duck's stock walk file says 0.5")
    ap.add_argument("--settings-source", required=True,
                    help="where those three values come from (a file, or the word ASSUMED and why)")
    ap.add_argument("--note", default="")
    a = ap.parse_args(argv)
    r = build(a.onnx, a.template, a.out, a.action_scale, a.legs_lowpass, a.head_lowpass, a.settings_source, a.note)
    s = r["run_settings"]
    print(f"bundle {a.out}: walk {r['replaces_sha256'][:12]} -> {r['onnx_sha256'][:12]} | runs with action scale "
          f"{s['action_scale']}, legs filter {s['legs_lowpass']}, head filter {s['head_lowpass']} "
          f"({r['run_settings_source']}); template had {r['template_run_settings_not_used']}")


if __name__ == "__main__":
    main()
