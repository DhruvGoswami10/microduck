"""Print an ONNX policy interface and metadata (read-only; added 2026-12-08 per Dhruv for the community-walk check)."""
import sys, onnx
for p in sys.argv[1:]:
    m = onnx.load(p, load_external_data=False)
    dims = lambda v: [d.dim_value or d.dim_param for d in v.type.tensor_type.shape.dim]
    print("=====", p)
    print("  in :", [(i.name, dims(i)) for i in m.graph.input][:3], " out:", [(o.name, dims(o)) for o in m.graph.output][:3])
    for kv in m.metadata_props:
        v = kv.value.replace("\n", " ")
        print(f"  meta {kv.key}: {v[:300]}")
