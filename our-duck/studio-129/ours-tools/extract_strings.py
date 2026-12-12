"""Find every piece of Chinese text Studio can put on screen (added 2026-12-08 per Dhruv: "our version", in English).

Reads the designer's source without changing it. Writes, per source file, the strings the English display layer
(web/ours/i18n.js) must know:
  static   - whole strings / text chunks:            "已卸力"
  patterns - strings built from parts, {0} {1} = the parts:  "主板 {0} °C，有点热"
  runs     - every unbroken run of Chinese inside any string (the last-resort word list)
Comments and docstrings are skipped: they never reach the screen.

    python3.13 ours-tools/extract_strings.py OUT_DIR        (needs Python 3.12+ for f-string tokens)
"""
import io
import json
import os
import re
import sys
import tokenize

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CJK = re.compile(r"[㐀-鿿豈-﫿]")
RUN = re.compile(r"[㐀-鿿豈-﫿　-〿！-｠‘-”·…—]+")
WS = re.compile(r"\s+")


def norm(s):
    return WS.sub(" ", s).strip()


def runs_of(s):
    out = set()
    for m in RUN.finditer(s):
        r = m.group(0).strip("　")
        if CJK.search(r):
            out.add(r)
    return out


# ---------------------------------------------------------------- JavaScript
REGEX_PREV = set("(,=:[!&|?{};+-*%<>~^") | {""}
REGEX_KW = {"return", "typeof", "case", "do", "else", "in", "of", "new", "delete", "void", "throw", "instanceof", "yield", "await"}
ESC = {"n": "\n", "t": "\t", "r": "\r", "b": "\b", "f": "\f", "v": "\v", "0": "\0"}


def cook(raw):
    out, i = [], 0
    while i < len(raw):
        c = raw[i]
        if c != "\\":
            out.append(c); i += 1; continue
        n = raw[i + 1] if i + 1 < len(raw) else ""
        if n in ESC:
            out.append(ESC[n]); i += 2
        elif n == "u":
            if raw[i + 2:i + 3] == "{":
                j = raw.index("}", i)
                out.append(chr(int(raw[i + 3:j], 16))); i = j + 1
            else:
                out.append(chr(int(raw[i + 2:i + 6], 16))); i += 6
        elif n == "x":
            out.append(chr(int(raw[i + 2:i + 4], 16))); i += 4
        elif n == "\n":
            i += 2
        else:
            out.append(n); i += 2
    return "".join(out)


def js_tokens(src):
    """Yield ('str', value, tag) and ('tpl', [chunks], tag) for every string / template literal.
    tag = the identifier right before a template (html``) or None. One code scanner serves the top level and
    every ${ } inside templates, so regex literals and comments are handled the same everywhere."""
    n = len(src)
    results = []
    st = {"prev": ""}

    def read_string(i):
        q = src[i]; j = i + 1; buf = []
        while j < n:
            c = src[j]
            if c == "\\":
                buf.append(src[j:j + 2]); j += 2; continue
            if c == q:
                return j + 1, cook("".join(buf))
            if c == "\n":
                raise ValueError(f"newline in string at {i}: {src[i:i+60]!r}")
            buf.append(c); j += 1
        raise ValueError("unterminated string")

    def read_template(i):
        chunks, buf = [], []
        while i < n:
            c = src[i]
            if c == "\\":
                buf.append(src[i:i + 2]); i += 2; continue
            if c == "`":
                chunks.append(cook("".join(buf)))
                return chunks, i + 1
            if c == "$" and src[i + 1:i + 2] == "{":
                chunks.append(cook("".join(buf))); buf = []
                st["prev"] = "("
                i = scan(i + 2, True)
                continue
            buf.append(c); i += 1
        raise ValueError("unterminated template")

    def scan(i, in_expr):
        depth = 1
        while i < n:
            c = src[i]
            if c in "\"'":
                i, val = read_string(i)
                results.append(("str", val, None)); st["prev"] = "s"; continue
            if c == "`":
                prev = st["prev"]
                tag = prev if re.fullmatch(r"[A-Za-z_$][\w$]*", prev or "") and prev not in REGEX_KW else None
                chunks, i = read_template(i + 1)
                results.append(("tpl", chunks, tag)); st["prev"] = "s"; continue
            if c == "/" and src[i + 1:i + 2] == "/":
                j = src.find("\n", i); i = n if j < 0 else j; continue
            if c == "/" and src[i + 1:i + 2] == "*":
                i = src.index("*/", i + 2) + 2; continue
            if c == "/":
                if st["prev"] in REGEX_PREV or st["prev"] in REGEX_KW:
                    j = i + 1; cls = False
                    while j < n:
                        d = src[j]
                        if d == "\\":
                            j += 2; continue
                        if d == "[":
                            cls = True
                        elif d == "]":
                            cls = False
                        elif d == "/" and not cls:
                            break
                        elif d == "\n":
                            raise ValueError(f"regex runs past line end at {i}: {src[i:i+50]!r}")
                        j += 1
                    j += 1
                    while j < n and src[j].isalpha():
                        j += 1
                    i = j; st["prev"] = "r"; continue
                st["prev"] = "/"; i += 1; continue
            if c.isspace():
                i += 1; continue
            if in_expr:
                if c == "{":
                    depth += 1
                elif c == "}":
                    depth -= 1
                    if depth == 0:
                        return i + 1
            m = re.match(r"[A-Za-z_$][\w$]*", src[i:i + 80])
            if m:
                st["prev"] = m.group(0); i += len(m.group(0)); continue
            m = re.match(r"\d[\w.]*", src[i:i + 80])
            if m:
                st["prev"] = "0"; i += len(m.group(0)); continue
            st["prev"] = c; i += 1
        if in_expr:
            raise ValueError("unterminated ${")
        return i

    scan(0, False)
    return results


TAG_RE = re.compile(r"<[^<>]*>")
ATTR_RE = re.compile(r"""\b(?:title|placeholder|aria-label|alt|label|value)\s*=\s*(?:"([^"]*)"|'([^']*)')""")


def html_pieces(chunks):
    """Text the htm template renders: text between tags (split at ${}), and quoted attribute values."""
    statics, pats = set(), set()
    for ch in chunks:
        for m in ATTR_RE.finditer(ch):
            v = m.group(1) if m.group(1) is not None else m.group(2)
            if CJK.search(v):
                statics.add(norm(v))
        for piece in TAG_RE.split(ch):
            # attribute fragments left over at chunk edges (e.g. ' title=') are not text
            if "=" in piece and re.search(r"\w+=\s*$", piece):
                continue
            t = norm(piece)
            if t and CJK.search(t):
                statics.add(t)
    # attribute values built from parts: title="${a} 还有 ${b}" -> a pattern over the chunk edges
    joined = "\u0000".join(chunks)
    for m in re.finditer(r"""\b(?:title|placeholder|aria-label|alt)\s*=\s*"([^"]*)\"""", joined):
        v = m.group(1)
        if "\u0000" in v and CJK.search(v):
            parts = v.split("\u0000")
            pats.add("".join(p + (f"{{{k}}}" if k < len(parts) - 1 else "") for k, p in enumerate(parts)))
    return statics, pats


def scan_js(path):
    src = open(path, encoding="utf-8").read()
    statics, pats, runs = set(), set(), set()
    for kind, val, tag in js_tokens(src):
        if kind == "str":
            if CJK.search(val):
                statics.add(norm(val)); runs |= runs_of(val)
        else:
            if not any(CJK.search(c) for c in val):
                continue
            for c in val:
                runs |= runs_of(c)
            if tag == "html":
                s, p = html_pieces(val)
                statics |= s; pats |= p
            elif tag in ("css",):
                continue
            else:
                if len(val) == 1:
                    statics.add(norm(val[0]))
                else:
                    pats.add(norm("".join(c + (f"{{{k}}}" if k < len(val) - 1 else "") for k, c in enumerate(val))))
                    for c in val:          # each static part on its own too (fallback)
                        if CJK.search(c):
                            statics.add(norm(c))
    return statics, pats, runs


# ---------------------------------------------------------------- Python
def scan_py(path):
    src = open(path, encoding="utf-8").read()
    statics, pats, runs = set(), set(), set()
    toks = list(tokenize.generate_tokens(io.StringIO(src).readline))
    i = 0
    prev_sig = tokenize.NEWLINE
    while i < len(toks):
        t = toks[i]
        if t.type == tokenize.STRING:
            # docstring / bare string statement: previous significant token ends a line, next one too
            j = i + 1
            while j < len(toks) and toks[j].type in (tokenize.NL, tokenize.COMMENT):
                j += 1
            bare = prev_sig in (tokenize.NEWLINE, tokenize.INDENT, tokenize.DEDENT, tokenize.ENCODING) and \
                j < len(toks) and toks[j].type in (tokenize.NEWLINE, tokenize.ENDMARKER)
            if not bare:
                try:
                    import ast
                    val = ast.literal_eval(t.string)
                except Exception:
                    val = None
                if isinstance(val, bytes):
                    val = None
                if isinstance(val, str) and CJK.search(val):
                    statics.add(norm(val)); runs |= runs_of(val)
            prev_sig = t.type; i += 1; continue
        if t.type == tokenize.FSTRING_START:
            # collect the f-string: middles = literal parts, {expr} = placeholders (nested f-strings flattened)
            parts, buf, level, k = [], [], 0, i + 1
            depth_f = 1
            while k < len(toks) and depth_f:
                u = toks[k]
                if u.type == tokenize.FSTRING_START:
                    depth_f += 1
                elif u.type == tokenize.FSTRING_END:
                    depth_f -= 1
                    if depth_f == 0:
                        break
                elif u.type == tokenize.FSTRING_MIDDLE and depth_f == 1 and level == 0:
                    buf.append(u.string.replace("{{", "{").replace("}}", "}"))
                elif u.type == tokenize.OP and u.string == "{" and depth_f == 1:
                    if level == 0:
                        parts.append("".join(buf)); buf = []
                    level += 1
                elif u.type == tokenize.OP and u.string == "}" and depth_f == 1:
                    level -= 1
                elif u.type == tokenize.FSTRING_MIDDLE and depth_f > 1 and CJK.search(u.string):
                    statics.add(norm(u.string)); runs |= runs_of(u.string)
                k += 1
            parts.append("".join(buf))
            if any(CJK.search(p) for p in parts):
                for p in parts:
                    runs |= runs_of(p)
                if len(parts) == 1:
                    statics.add(norm(parts[0]))
                else:
                    pats.add(norm("".join(p + (f"{{{m}}}" if m < len(parts) - 1 else "") for m, p in enumerate(parts))))
                    for p in parts:
                        if CJK.search(p):
                            statics.add(norm(p))
            prev_sig = tokenize.STRING; i = k + 1; continue
        if t.type not in (tokenize.NL, tokenize.COMMENT):
            prev_sig = t.type
        i += 1
    return statics, pats, runs


SOURCES = ["web/*.js", "web/m/*.js", "web/*.html", "studio/*.py", "studio/bus/*.py"]


def main(out_dir):
    import glob
    os.makedirs(out_dir, exist_ok=True)
    total = {"static": 0, "patterns": 0, "runs": 0}
    allrun = set()
    for pat in SOURCES:
        for f in sorted(glob.glob(os.path.join(HERE, pat))):
            rel = os.path.relpath(f, HERE)
            if "/vendor/" in rel or rel.startswith("web/ours/"):
                continue
            if f.endswith(".py"):
                s, p, r = scan_py(f)
            elif f.endswith(".html"):
                src = open(f, encoding="utf-8").read()
                s = {norm(x) for x in TAG_RE.split(src) if CJK.search(x)}; p = set(); r = set().union(*[runs_of(x) for x in s]) if s else set()
            else:
                s, p, r = scan_js(f)
            if not (s or p):
                continue
            allrun |= r
            name = rel.replace("/", "__")
            json.dump({"file": rel, "static": sorted(s), "patterns": sorted(p), "runs": sorted(r)},
                      open(os.path.join(out_dir, name + ".json"), "w", encoding="utf-8"), ensure_ascii=False, indent=0)
            total["static"] += len(s); total["patterns"] += len(p); total["runs"] += len(r)
            print(f"{rel:34s} static={len(s):4d} patterns={len(p):4d} runs={len(r):4d}")
    print("TOTAL", total, "unique runs", len(allrun))


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else os.path.join(HERE, "ours-tools", "strings"))
