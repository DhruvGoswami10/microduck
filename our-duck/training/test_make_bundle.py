#!/usr/bin/env python3
"""Tests for make_bundle.py. Added 2026-12-11 per Dhruv with the bug they guard:
on 8 Dec make_bundle copied the template's smoothing filter (legs 0.7, head 0.5) onto every walk.
These FAIL on the 8 Dec version (it had no run-setting arguments and kept 0.7 / 0.5).

    python3 -m unittest test_make_bundle -v      (needs the `onnx` package: run it in the training venv)
"""
import hashlib
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import onnx
from onnx import TensorProto, helper

HERE = Path(__file__).resolve().parent
SCRIPT = HERE / "make_bundle.py"


def tiny_onnx(path: Path, bias: float, n_in: int = 61, n_out: int = 14):
    """A walk-shaped model (61 -> 14) small enough for a test. `bias` only makes two files differ."""
    w = helper.make_tensor("w", TensorProto.FLOAT, [n_in, n_out], [bias] * (n_in * n_out))
    node = helper.make_node("MatMul", ["obs", "w"], ["actions"])
    graph = helper.make_graph([node], "g", [helper.make_tensor_value_info("obs", TensorProto.FLOAT, [1, n_in])],
                              [helper.make_tensor_value_info("actions", TensorProto.FLOAT, [1, n_out])], [w])
    onnx.save(helper.make_model(graph, opset_imports=[helper.make_opsetid("", 13)]), str(path))


def template(root: Path) -> Path:
    """A policies dir shaped like the duck's: walk/ with the files robotd checks, plus one other slot."""
    walk = root / "policies-template" / "walk"
    walk.mkdir(parents=True)
    tiny_onnx(walk / "policy.onnx", 0.0)
    sha = hashlib.sha256((walk / "policy.onnx").read_bytes()).hexdigest()
    (walk / "manifest.json").write_text(json.dumps({"onnx_sha256": sha, "task": "T"}))
    (walk / "deployment-runtime.json").write_text(json.dumps({"model_sha256": sha}))
    (walk / "deployment-execution.json").write_text(json.dumps({
        "schema": "microduck-runtime-execution/v1", "model_sha256": sha, "mode": "uniform",
        "action_scale": 1.0, "head_lowpass": 0.5, "legs_lowpass": 0.7}))
    (root / "policies-template" / "sitstand").mkdir()
    (root / "policies-template" / "sitstand" / "policy.onnx").write_bytes(b"other slot")
    return root / "policies-template"


def run(*args):
    return subprocess.run([sys.executable, "-I", str(SCRIPT), *map(str, args)], capture_output=True, text=True)


class MakeBundle(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.tpl = template(self.root)
        self.new = self.root / "new.onnx"
        tiny_onnx(self.new, 0.25)
        self.out = self.root / "policies-new"

    def tearDown(self):
        self.tmp.cleanup()

    def base(self):
        return ["--onnx", self.new, "--template", self.tpl, "--out", self.out]

    def test_refuses_to_guess_the_run_settings(self):
        """THE BUG: no stated settings must be an error, never a silent copy of the template's filter."""
        r = run(*self.base(), "--note", "no settings given")
        self.assertNotEqual(r.returncode, 0, "packaged a walk without being told its run settings")
        self.assertFalse(self.out.exists(), "left a bundle behind after refusing")
        for flag in ("--action-scale", "--legs-lowpass", "--head-lowpass", "--settings-source"):
            self.assertIn(flag, r.stderr)

    def test_each_setting_is_required_on_its_own(self):
        full = {"--action-scale": "1.0", "--legs-lowpass": "1.0", "--head-lowpass": "1.0", "--settings-source": "x"}
        for missing in full:
            args = [v for k in full if k != missing for v in (k, full[k])]
            r = run(*self.base(), *args)
            self.assertNotEqual(r.returncode, 0, f"accepted a bundle without {missing}")

    def test_stated_settings_are_what_robotd_will_read(self):
        r = run(*self.base(), "--action-scale", "1.0", "--legs-lowpass", "1.0", "--head-lowpass", "1.0",
                "--settings-source", "walk.metadata.json: scale1; no EMA")
        self.assertEqual(r.returncode, 0, r.stderr)
        walk = self.out / "walk"
        sha = hashlib.sha256((walk / "policy.onnx").read_bytes()).hexdigest()
        ex = json.loads((walk / "deployment-execution.json").read_text())
        self.assertEqual((ex["action_scale"], ex["legs_lowpass"], ex["head_lowpass"]), (1.0, 1.0, 1.0))
        self.assertEqual(ex["model_sha256"], sha)
        self.assertEqual(ex["schema"], "microduck-runtime-execution/v1")       # the rest of the file is kept
        self.assertEqual(json.loads((walk / "manifest.json").read_text())["onnx_sha256"], sha)
        self.assertEqual(json.loads((walk / "deployment-runtime.json").read_text())["model_sha256"], sha)
        prov = json.loads((walk / "OUR-PROVENANCE.json").read_text())
        self.assertEqual(prov["run_settings"], {"action_scale": 1.0, "legs_lowpass": 1.0, "head_lowpass": 1.0})
        self.assertEqual(prov["run_settings_source"], "walk.metadata.json: scale1; no EMA")
        self.assertEqual(prov["template_run_settings_not_used"],
                         {"action_scale": 1.0, "legs_lowpass": 0.7, "head_lowpass": 0.5})
        self.assertIn("legs filter 1.0", r.stdout)                              # it says out loud what it wrote
        self.assertEqual((self.out / "sitstand" / "policy.onnx").read_bytes(), b"other slot")

    def test_the_duck_stock_filter_can_still_be_asked_for_explicitly(self):
        r = run(*self.base(), "--action-scale", "1.0", "--legs-lowpass", "0.7", "--head-lowpass", "0.5",
                "--settings-source", "the duck's own deployment-execution.json, 7 Dec")
        self.assertEqual(r.returncode, 0, r.stderr)
        ex = json.loads((self.out / "walk" / "deployment-execution.json").read_text())
        self.assertEqual((ex["legs_lowpass"], ex["head_lowpass"]), (0.7, 0.5))

    def test_the_template_is_never_changed(self):
        before = (self.tpl / "walk" / "deployment-execution.json").read_text()
        run(*self.base(), "--action-scale", "1.0", "--legs-lowpass", "1.0", "--head-lowpass", "1.0",
            "--settings-source", "x")
        self.assertEqual((self.tpl / "walk" / "deployment-execution.json").read_text(), before)

    def test_bad_values_are_refused(self):
        for flag, bad in (("--legs-lowpass", "0"), ("--legs-lowpass", "1.5"), ("--head-lowpass", "-0.1"),
                          ("--action-scale", "0"), ("--action-scale", "abc")):
            ok = {"--action-scale": "1.0", "--legs-lowpass": "1.0", "--head-lowpass": "1.0"}
            ok[flag] = bad
            r = run(*self.base(), *[v for k in ok for v in (k, ok[k])], "--settings-source", "x")
            self.assertNotEqual(r.returncode, 0, f"accepted {flag} {bad}")
        r = run(*self.base(), "--action-scale", "1.0", "--legs-lowpass", "1.0", "--head-lowpass", "1.0",
                "--settings-source", "   ")
        self.assertNotEqual(r.returncode, 0, "accepted an empty settings source")

    def test_missing_execution_file_is_refused(self):
        (self.tpl / "walk" / "deployment-execution.json").unlink()
        r = run(*self.base(), "--action-scale", "1.0", "--legs-lowpass", "1.0", "--head-lowpass", "1.0",
                "--settings-source", "x")
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("deployment-execution.json", r.stderr + r.stdout)

    def test_a_different_interface_is_refused(self):
        tiny_onnx(self.new, 0.25, n_in=60)
        r = run(*self.base(), "--action-scale", "1.0", "--legs-lowpass", "1.0", "--head-lowpass", "1.0",
                "--settings-source", "x")
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("interface differs", r.stderr + r.stdout)


if __name__ == "__main__":
    unittest.main()
