"""Check the published Headstand sequence in its reference simulator."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys


TOOLS_REVISION = "ffc7148033e18a381395d8398bdfc96b702d7ba7"
TRAINING_REVISION = "29ed59c08d1253b6e898330acbb105b8eab0cabc"
MODELS = Path(__file__).resolve().parent / "sim-models"


def verify_checkout(path, revision):
    actual = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=path, text=True).strip()
    if actual != revision:
        raise ValueError(f"Expected {revision} in {path}, found {actual}")
    tracked_changes = subprocess.check_output(
        ["git", "status", "--porcelain", "--untracked-files=no", "--ignore-submodules=untracked"],
        cwd=path,
        text=True,
    )
    if tracked_changes.strip():
        raise ValueError(f"Use an unmodified tracked checkout at {path}")


def verify_models():
    for entry in json.loads((MODELS / "sources.json").read_text()):
        model = MODELS / entry["stage"] / "policy.onnx"
        digest = hashlib.sha256(model.read_bytes()).hexdigest()
        if digest != entry["sha256"]:
            raise ValueError(f"Hash mismatch for {model}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path, help="Pinned microduck-headstand repository with its submodule")
    parser.add_argument("--episodes", type=int, default=4)
    parser.add_argument("--seed", type=int, default=0)
    parser.add_argument("--report", type=Path, default=Path("headstand-onnx-check.json"))
    parser.add_argument("--video", type=Path, help="Render the first simulated rollout to an MP4")
    args = parser.parse_args()

    source = args.source.resolve()
    report = args.report.resolve()
    training = source / "microduck_rl"
    verify_checkout(source, TOOLS_REVISION)
    verify_checkout(training, TRAINING_REVISION)
    verify_models()
    sys.path[:0] = [str(source / "tools"), str(training / "src")]

    import numpy as np
    import onnxruntime as ort
    import torch
    import routine_full as evaluator

    def load_onnx(path):
        options = ort.SessionOptions()
        options.intra_op_num_threads = 1
        options.inter_op_num_threads = 1
        session = ort.InferenceSession(path, sess_options=options, providers=["CPUExecutionProvider"])
        inputs = session.get_inputs()
        outputs = session.get_outputs()
        if len(inputs) != 1 or len(outputs) != 1 or inputs[0].shape != [1, 61] or outputs[0].shape != [1, 14]:
            raise ValueError(f"Unexpected tensor contract in {path}")
        if inputs[0].type != "tensor(float)" or outputs[0].type != "tensor(float)":
            raise ValueError(f"Unexpected tensor type in {path}")

        def infer(observation):
            actor = observation["actor"].detach().cpu().numpy().astype(np.float32)
            batches = [session.run(None, {inputs[0].name: row[None, :]})[0] for row in actor]
            return torch.from_numpy(np.concatenate(batches))

        return infer

    def load_stage(task, path, _wrapped):
        evaluator.CHECKPOINT_FILES[task] = {
            "artifact": str(Path(path).relative_to(MODELS)),
            "onnx_sha256": hashlib.sha256(Path(path).read_bytes()).hexdigest(),
        }
        return load_onnx(path)

    # Keep the evaluator and its contact gates untouched. Use published ONNX
    # artifacts for inference in place of its original training checkpoints.
    evaluator.torch_policy = load_stage
    evaluator.onnx_policy = load_onnx

    def model(stage):
        return str(MODELS / stage / "policy.onnx")

    sys.argv = [
        "routine_full.py",
        "--fold", model("fold"),
        "--legs-together", model("legs-together"),
        "--roll", model("backroll"),
        "--split", model("split"),
        "--switch", model("switch"),
        "--splitover", model("splitover"),
        "--stand", model("microduck-policies"),
        "--switch-hold-s", "1",
        "--single-switch",
        "--hold-s", "2",
        "--settle-s", "1",
        "--pike-settle-s", "0",
        "--episodes", str(args.episodes),
        "--seconds", "18",
        "--seed", str(args.seed),
        "--json", str(report),
    ]
    if args.video is not None:
        sys.argv.extend(("--video", str(args.video.resolve())))
    os.chdir(training)
    evaluator.main()


if __name__ == "__main__":
    main()
