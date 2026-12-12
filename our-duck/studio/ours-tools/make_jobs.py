"""Split the extracted strings into translation jobs (added 2026-12-08 per Dhruv). Each unique string is in one job.

    python3 ours-tools/make_jobs.py STRINGS_DIR JOBS_DIR N
Writes JOBS_DIR/job-XX.json = [{"id": "s123", "kind": "static|pattern|run", "zh": "...", "files": [...]}]
Safety-critical files go first so they land together and get the most careful pass.
"""
import json
import os
import sys

FIRST = ["studio/servo_ops.py", "web/servo.js", "studio/servo.py", "studio/estop.py", "studio/bus/feetech.py",
         "studio/helper.py", "studio/commit.py", "studio/imu.py", "studio/imu_calib.py", "web/imu.js",
         "studio/onboard.py", "studio/startup.py", "studio/startup_status.py", "web/startup-status.js",
         "web/app.js", "studio/state.py", "studio/app.py"]


def main(sdir, jdir, n):
    os.makedirs(jdir, exist_ok=True)
    data = {}
    for f in os.listdir(sdir):
        if f.endswith(".json"):
            d = json.load(open(os.path.join(sdir, f), encoding="utf-8"))
            data[d["file"]] = d
    order = [f for f in FIRST if f in data] + sorted(f for f in data if f not in FIRST)
    seen = {}            # (kind, zh) -> item
    items = []
    statics = set()
    for d in data.values():
        statics |= set(d["static"])
    for f in order:
        d = data[f]
        for kind, key in (("static", "static"), ("pattern", "patterns"), ("run", "runs")):
            for zh in d[key]:
                if kind == "run" and zh in statics:
                    continue
                k = (kind, zh)
                if k in seen:
                    if f not in seen[k]["files"] and len(seen[k]["files"]) < 3:
                        seen[k]["files"].append(f)
                    continue
                it = {"id": f"{kind[0]}{len(items)}", "kind": kind, "zh": zh, "files": [f]}
                seen[k] = it
                items.append(it)
    total = sum(len(i["zh"]) for i in items)
    per = total / n
    jobs, cur, size = [], [], 0
    for it in items:
        cur.append(it); size += len(it["zh"])
        if size >= per and len(jobs) < n - 1:
            jobs.append(cur); cur, size = [], 0
    if cur:
        jobs.append(cur)
    for k, job in enumerate(jobs, 1):
        json.dump(job, open(os.path.join(jdir, f"job-{k:02d}.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=0)
        files = sorted({f for i in job for f in i["files"][:1]})
        print(f"job-{k:02d}: {len(job):5d} items {sum(len(i['zh']) for i in job):6d} chars  files: {', '.join(files)[:150]}")
    print("items", len(items), "chars", total)


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2], int(sys.argv[3]))
