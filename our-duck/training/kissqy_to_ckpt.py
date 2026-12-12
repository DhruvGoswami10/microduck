#!/usr/bin/env python3
"""Turn kissqy's deployed walk (policy.onnx, sha 1cbf8730) into an rsl_rl checkpoint we can fine-tune.

Added 2026-12-08 per Dhruv: the fix is trained FROM the walk his duck already runs, so the result keeps
its interface (61 obs -> 14 actions, normalizer embedded, same contract) and only learns what's new.

    kissqy_to_ckpt.py POLICY.onnx TEMPLATE.pt OUT.pt [--std 0.25]

- actor: the ONNX's four Gemm layers (mlp.0/2/4/6) and its embedded observation normalizer
  (mean, and std from the Div constant; var = std^2; count large so it barely drifts at first).
- action noise std: --std (kissqy's final std is not in the ONNX; 0.25 keeps exploration modest).
- critic: shapes from TEMPLATE (a checkpoint of the same task, so the privileged-obs size is right),
  weights re-initialised, normalizer reset — a fresh critic; nothing of the template's values survive.
- optimizer state: fresh Adam moments, the template's param groups, lr --lr (rsl_rl load() restores it).
"""
import argparse

import numpy as np
import onnx
import torch
from onnx import numpy_helper


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("onnx_path")
    ap.add_argument("template")
    ap.add_argument("out")
    ap.add_argument("--std", type=float, default=0.25)
    # 1e12, not 1e7 (changed 2026-12-08 per Dhruv): at 1e7 the normaliser moved ~38 % toward the training
    # world's statistics in 100 iterations of 2048 envs, and the baked-in normaliser is part of his walk.
    ap.add_argument("--count", type=float, default=1e12)
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--lr", type=float, default=1e-4, help="starting learning rate (adaptive schedule takes over)")
    ap.add_argument("--eps", type=float, default=1e-2, help="rsl_rl EmpiricalNormalization eps")
    ap.add_argument("--step-counter", type=int, default=230376, help="env step counter = kissqy's final training_step")
    a = ap.parse_args()

    model = onnx.load(a.onnx_path)
    init = {t.name: numpy_helper.to_array(t) for t in model.graph.initializer}
    ops = [n.op_type for n in model.graph.node]
    if ops != ["Sub", "Div", "Gemm", "Elu", "Gemm", "Elu", "Gemm", "Elu", "Gemm"]:
        raise SystemExit(f"unexpected graph {ops}")
    div_const = [n for n in model.graph.node if n.op_type == "Div"][0].input[1]
    mean = init["obs_normalizer._mean"].astype(np.float32)
    std = init[div_const].astype(np.float32)

    tmpl = torch.load(a.template, map_location="cpu", weights_only=False)
    actor = {k: v.clone() for k, v in tmpl["actor_state_dict"].items()}
    for k in ("mlp.0.weight", "mlp.0.bias", "mlp.2.weight", "mlp.2.bias", "mlp.4.weight", "mlp.4.bias",
              "mlp.6.weight", "mlp.6.bias"):
        src = torch.from_numpy(init[k].astype(np.float32))
        if tuple(src.shape) != tuple(actor[k].shape):
            raise SystemExit(f"{k}: onnx {tuple(src.shape)} vs template {tuple(actor[k].shape)}")
        actor[k] = src
    # rsl_rl's normalizer computes (x - mean) / (_std + eps) with eps = 0.01, and kissqy's ONNX Div
    # constant ALREADY is _std + eps. Store _std = Div - eps, or eps gets added twice (bug found
    # 2026-12-08 per Dhruv: our export then differed from his walk by up to 10.9 in action).
    std_param = np.maximum(std - a.eps, 1e-6)
    actor["obs_normalizer._mean"] = torch.from_numpy(mean).reshape(actor["obs_normalizer._mean"].shape)
    actor["obs_normalizer._std"] = torch.from_numpy(std_param).reshape(actor["obs_normalizer._std"].shape)
    actor["obs_normalizer._var"] = actor["obs_normalizer._std"] ** 2
    actor["obs_normalizer.count"] = torch.tensor(a.count)
    actor["distribution.std_param"] = torch.full_like(actor["distribution.std_param"], a.std)

    torch.manual_seed(a.seed)
    critic = {}
    for k, v in tmpl["critic_state_dict"].items():
        if k.endswith(".weight") and v.dim() == 2:
            w = torch.empty_like(v)
            torch.nn.init.kaiming_uniform_(w, a=5 ** 0.5)     # torch.nn.Linear's own default init
            critic[k] = w
        elif k.endswith(".bias"):
            fan_in = tmpl["critic_state_dict"][k.replace(".bias", ".weight")].shape[1]
            bound = 1 / fan_in ** 0.5
            critic[k] = torch.empty_like(v).uniform_(-bound, bound)
        elif k.endswith("_mean"):
            critic[k] = torch.zeros_like(v)
        elif k.endswith("_var") or k.endswith("_std"):
            critic[k] = torch.ones_like(v)
        elif k.endswith("count"):
            critic[k] = torch.zeros_like(v)
        else:
            critic[k] = v.clone()
    # common_step_counter = kissqy's own final training step (deployment-runtime.json: 230376), so every
    # step-based curriculum resumes where his walk finished training (the repo's warm-start rule: a
    # loaded policy was trained under the final stage). Iterations still count from 0.
    out = {"actor_state_dict": actor, "critic_state_dict": critic, "iter": 0,
           "infos": {"env_state": {"common_step_counter": a.step_counter},
                     "source": f"kissqy walk {a.onnx_path} converted 2026-12-08 per Dhruv; fresh critic"}}
    if "optimizer_state_dict" in tmpl:
        # rsl_rl's load() restores the optimizer too. Give it FRESH Adam moments (empty state) with the
        # template's param-group layout (same network, so the same groups) and a fine-tuning lr.
        groups = []
        for g in tmpl["optimizer_state_dict"]["param_groups"]:
            g = dict(g)
            g["lr"] = a.lr
            groups.append(g)
        out["optimizer_state_dict"] = {"state": {}, "param_groups": groups}
    # Self-check: the checkpoint's actor, run exactly as rsl_rl runs it, must reproduce the ONNX.
    import onnxruntime as ort
    sess = ort.InferenceSession(a.onnx_path)
    x = np.random.default_rng(0).normal(0, 1, (128, mean.shape[-1])).astype(np.float32)
    ref = np.concatenate([sess.run(None, {sess.get_inputs()[0].name: x[i:i + 1]})[0] for i in range(len(x))])
    h = (torch.from_numpy(x) - actor["obs_normalizer._mean"]) / (actor["obs_normalizer._std"] + a.eps)
    for i in (0, 2, 4):
        h = torch.nn.functional.elu(h @ actor[f"mlp.{i}.weight"].T + actor[f"mlp.{i}.bias"])
    got = (h @ actor["mlp.6.weight"].T + actor["mlp.6.bias"]).numpy()
    err = float(np.abs(ref - got).max())
    if err > 1e-4:
        raise SystemExit(f"self-check FAILED: checkpoint actor differs from the ONNX by {err}")
    print(f"self-check: checkpoint actor (rsl_rl normalizer, eps {a.eps}) == ONNX within {err:.1e}")
    torch.save(out, a.out)
    print(f"wrote {a.out}: actor from {a.onnx_path}, std {a.std}, normalizer count {a.count:g}, fresh critic")


if __name__ == "__main__":
    main()
