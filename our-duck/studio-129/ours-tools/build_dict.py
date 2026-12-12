"""Build web/ours/en.json, the English display layer's dictionary (added 2026-12-08 per Dhruv).

    python3 ours-tools/build_dict.py            # all finished jobs + overrides.json
Inputs:
  ours-tools/i18n-jobs/job-*.json   what to translate (id, kind, zh)
  ours-tools/i18n-out/job-*.json    the translations ({id: english}); parts (job-XX.partN.json) are ignored
  ours-tools/overrides.json         our hand fixes {"static": {zh: en}, "patterns": {zh: en}, "runs": {zh: en}} (win)
Output: web/ours/en.json = {"static": {...}, "patterns": [[zh, en], ...], "runs": {...}, "built": "...", "count": {...}}
"""
import datetime
import glob
import json
import os
import re

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(os.path.dirname(HERE), "web", "ours", "en.json")


def main():
    static, patterns, runs = {}, {}, {}
    jobs_done, jobs_missing = [], []
    for jf in sorted(glob.glob(os.path.join(HERE, "i18n-jobs", "job-*.json"))):
        num = re.search(r"job-(\d+)\.json$", jf).group(1)
        of = os.path.join(HERE, "i18n-out", f"job-{num}.json")
        if not os.path.exists(of):
            jobs_missing.append(num)
            continue
        tr = json.load(open(of, encoding="utf-8"))
        jobs_done.append(num)
        for it in json.load(open(jf, encoding="utf-8")):
            en = tr.get(it["id"])
            if not isinstance(en, str) or not en.strip():
                continue
            {"static": static, "pattern": patterns, "run": runs}[it["kind"]][it["zh"]] = en
    ov_path = os.path.join(HERE, "overrides.json")
    if os.path.exists(ov_path):
        ov = json.load(open(ov_path, encoding="utf-8"))
        static.update(ov.get("static", {}))
        patterns.update(ov.get("patterns", {}))
        runs.update(ov.get("runs", {}))
    out = {"built": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"),
           "count": {"static": len(static), "patterns": len(patterns), "runs": len(runs),
                     "jobs": jobs_done, "jobs_missing": jobs_missing},
           "static": static, "patterns": sorted(patterns.items()), "runs": runs}
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, separators=(",", ":"))
    print(f"wrote {OUT}: {out['count']}  {os.path.getsize(OUT) // 1024} KB")


if __name__ == "__main__":
    main()
