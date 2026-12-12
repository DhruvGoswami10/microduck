"""Outline every artboard of his UI design (added 2026-12-08 per Dhruv: "here is the link for full UI").

Reads ours-ui2/design/*.dc.html (copies of his Claude Design canvas) and prints, per artboard: size, title, h1/h2,
section labels, buttons, links, switches and the labels in its sample data. Read-only; data from the canvas.
"""
import html, json, re, sys
from pathlib import Path
D = Path(__file__).resolve().parent.parent / "design"
canvas = json.loads((D / "canvas.json").read_text())
def text(s):
    s = re.sub(r"<svg.*?</svg>", "", s, flags=re.S)
    s = re.sub(r"<[^>]+>", " ", s)
    return re.sub(r"\s+", " ", html.unescape(s)).strip()
out = []
for name in canvas["order"]:
    b = canvas["boards"][name]; src = (D / name).read_text()
    body = src.split("<x-dc>", 1)[-1].split("</x-dc>", 1)[0]
    script = src.split('data-dc-script', 1)[-1]
    out.append(f"\n## {b.get('title', name)}  ({name}, {b['w']}x{b['h']})")
    h = [text(m) for m in re.findall(r"<h1[^>]*>(.*?)</h1>", body, re.S)]
    h2 = [text(m) for m in re.findall(r"<h2[^>]*>(.*?)</h2>", body, re.S)]
    secs = re.findall(r'<section[^>]*aria-label="([^"]+)"', body)
    btns = [text(m) for m in re.findall(r"<button[^>]*>(.*?)</button>", body, re.S)]
    links = [text(m) for m in re.findall(r"<a [^>]*>(.*?)</a>", body, re.S)]
    navless = [l for l in links if l not in ("Overview", "Controller", "Microphone", "Camera", "ToF", "Servos", "IMU", "Motion", "Logs", "Open on phone", "Light mode", "Settings")]
    labels = re.findall(r"label: '([^']+)'", script) + re.findall(r"title: '([^']+)'", script)
    out.append(f"- h1: {h}")
    if h2: out.append(f"- cards (h2): {h2}")
    if secs: out.append(f"- sections: {secs}")
    if btns: out.append(f"- buttons: {sorted(set(b for b in btns if b))}")
    if navless: out.append(f"- links: {sorted(set(l for l in navless if l))}")
    if labels: out.append(f"- data labels: {labels[:40]}")
print("\n".join(out))
