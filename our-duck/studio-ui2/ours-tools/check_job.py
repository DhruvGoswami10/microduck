"""Check (and merge) one translation job's output (added 2026-12-08 per Dhruv).

    python3 ours-tools/check_job.py 03
Reads i18n-jobs/job-03.json and every i18n-out/job-03*.json part ({"<id>": "<english>"}), merges the parts into
i18n-out/job-03.json, and prints what is wrong: missing ids, Chinese left, placeholders changed, emojis.
Exit 0 only when the job is complete and clean.
"""
import glob
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
CJK = re.compile(r"[㐀-鿿豈-﫿　-〿！-｠]")
EMOJI = re.compile("[\U0001F300-\U0001FAFF☀-⛿✀-➿️]")
PH = re.compile(r"\{\d+\}")
ALLOWED_SYMBOLS = set("✓✗✔✕✖☐☑★☆")


def main(num):
    job = json.load(open(os.path.join(HERE, "i18n-jobs", f"job-{num}.json"), encoding="utf-8"))
    merged = {}
    for p in sorted(glob.glob(os.path.join(HERE, "i18n-out", f"job-{num}*.json"))):
        d = json.load(open(p, encoding="utf-8"))
        merged.update(d)
    want = {it["id"]: it for it in job}
    problems = []
    for i, it in want.items():
        en = merged.get(i)
        if not isinstance(en, str) or not en.strip():
            problems.append(f"{i} MISSING  zh={it['zh']!r}")
            continue
        if CJK.search(en):
            problems.append(f"{i} CHINESE LEFT  en={en!r}")
        if sorted(PH.findall(en)) != sorted(PH.findall(it["zh"])):
            problems.append(f"{i} PLACEHOLDERS zh={PH.findall(it['zh'])} en={PH.findall(en)}  en={en!r}")
        bad = [c for c in EMOJI.findall(en) if c not in ALLOWED_SYMBOLS and c not in it["zh"]]
        if bad:
            problems.append(f"{i} EMOJI {bad} en={en!r}")
    extra = sorted(set(merged) - set(want))
    if extra:
        problems.append(f"unknown ids: {extra[:10]}")
    clean = {i: merged[i] for i in want if isinstance(merged.get(i), str)}
    json.dump(clean, open(os.path.join(HERE, "i18n-out", f"job-{num}.json"), "w", encoding="utf-8"),
              ensure_ascii=False, indent=0)
    for p in glob.glob(os.path.join(HERE, "i18n-out", f"job-{num}.part*.json")):
        pass   # parts are kept until the job is clean; delete them yourself after exit 0
    print(f"job-{num}: {len(clean)}/{len(want)} translated, {len(problems)} problems")
    for line in problems[:60]:
        print("  " + line)
    sys.exit(0 if not problems else 1)


if __name__ == "__main__":
    main(sys.argv[1])
