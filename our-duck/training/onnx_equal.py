#!/usr/bin/env python3
"""Two walk ONNX files give the same actions (added 2026-12-08 per Dhruv; guards the converter/export path).
    onnx_equal.py A.onnx B.onnx [tolerance]      exit 1 if max |diff| > tolerance (default 1e-4)
"""
import sys
import numpy as np
import onnxruntime as ort
a, b = (ort.InferenceSession(p) for p in sys.argv[1:3])
tol = float(sys.argv[3]) if len(sys.argv) > 3 else 1e-4
x = np.random.default_rng(7).normal(0, 1, (256, a.get_inputs()[0].shape[1])).astype(np.float32)
d = max(float(np.abs(a.run(None, {a.get_inputs()[0].name: x[i:i + 1]})[0]
                     - b.run(None, {b.get_inputs()[0].name: x[i:i + 1]})[0]).max()) for i in range(len(x)))
print(f"max |diff| {d:.2e} (tolerance {tol:g}) -> {'SAME' if d <= tol else 'DIFFERENT'}")
sys.exit(0 if d <= tol else 1)
