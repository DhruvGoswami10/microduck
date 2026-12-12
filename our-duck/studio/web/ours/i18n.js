// English display layer for Our Duck Studio (added 2026-12-08 per Dhruv: "our version", in English).
//
// The designer's code and its tests stay in Chinese. This module translates text at the moment it is shown:
//   1. exact:    the whole string is in the dictionary            "已卸力" -> "limp"
//   2. pattern:  a string built from parts ({0} {1} = the parts)   "主板 81 °C，有点热" -> "Board 81 °C, getting hot"
//   3. pieces:   every run of Chinese inside it, by the word list  (last resort; logged as "partial")
// A string with no known translation is shown as it is (Chinese), never blank, and is counted in missing().
// Multi-line text is translated line by line. Results are cached (texts repeat every state push).

const CJK = /[㐀-鿿豈-﫿]/;
const RUN = /[㐀-鿿豈-﫿　-〿！-｠‘-”·…—]+/g;
const PUNCT = { '，': ', ', '。': '. ', '：': ': ', '；': '; ', '！': '! ', '？': '? ', '（': ' (', '）': ') ',
  '「': '"', '」': '"', '『': '"', '』': '"', '“': '"', '”': '"', '‘': "'", '’': "'", '、': ', ', '…': '…', '—': '—',
  '·': '·', '　': ' ', '【': '[', '】': ']', '《': '"', '》': '"', '～': '~', '％': '%', '＋': '+', '／': '/' };

let STATIC = Object.create(null);
let RUNS = Object.create(null);
let QPIECES = Object.create(null);   // pieces of quoted sentences: whole-text matches only (never inside a word)
let PATTERNS = [];          // [{re, en, weight, anchor}]
const cache = new Map();
const missing = new Map();  // text -> 'none' | 'partial'
let ready = false;

function escapeRe(s) { return s.replace(/[.*+?^${}()|[\]\\]/g, '\\$&'); }

export function load(dict) {
  STATIC = Object.assign(Object.create(null), dict.static || {});
  RUNS = Object.assign(Object.create(null), dict.runs || {});
  QPIECES = Object.create(null);
  PATTERNS = [];
  for (const [zh, en] of dict.patterns || []) {
    const parts = zh.split(/\{(\d+)\}/);
    let src = '^', order = [], weight = 0, anchor = '';
    for (let i = 0; i < parts.length; i++) {
      if (i % 2 === 0) {
        const lit = parts[i];
        src += escapeRe(lit).replace(/ /g, '\\s*');
        weight += lit.replace(/\s/g, '').length;
        if (CJK.test(lit) && lit.length > anchor.length) anchor = lit.trim();
      } else { src += '([\\s\\S]*?)'; order.push(+parts[i]); }
    }
    src += '$';
    // Too generic to trust: "{0}已{1}" would turn any text with 已 in it into "{0}: {1}, done". A pattern with two
    // or more blanks needs 3+ characters of its own. (Found 8 Dec: "已卸力 ✓" came out ": Go limp ✓, done".)
    if (!anchor || (order.length >= 2 && weight < 3)) continue;
    try { PATTERNS.push({ re: new RegExp(src), en, order, weight, anchor }); } catch { /* skip a bad one */ }
  }
  PATTERNS.sort((a, b) => b.weight - a.weight);  // most specific first
  // The designer bolds quoted words by splitting a sentence at its quote marks: "A「B」C" is shown as the pieces
  // "A「", "B", "」C". Give every such piece its own entry, cut from the full sentence's translation at its
  // quote marks ('A "B" C'), when both have the same number of quoted parts. (Added 8 Dec: pieces showed Chinese.)
  for (const [zh, en] of Object.entries(dict.static || {})) {
    if (!zh.includes('\u300c')) continue;
    const zp = zh.split(/(?<=\u300c)|(?=\u300d)/);
    const ep = en.split('"');
    if (ep.length !== zp.length) continue;
    zp.forEach((piece, i) => {
      const k = piece.replace(/\s+/g, ' ').trim();
      // only the pieces around the quoted word; the quoted word itself is in the dictionary on its own
      if (!k || !(k.startsWith('\u300d') || k.endsWith('\u300c')) || STATIC[k] !== undefined || QPIECES[k] !== undefined) return;
      let e = ep[i];
      if (piece.startsWith('\u300d')) e = '"' + e;
      if (piece.endsWith('\u300c')) e = e + '"';
      QPIECES[k] = e;
    });
  }
  cache.clear();
  ready = true;
}

// A string the designer built from parts the dictionary knows separately: translate it sentence by sentence, then
// clause by clause (。 ； ： ，), each part with its full translation. Only used when every part comes out English.
const SEPS = [['\u3002', '. '], ['\uff1b', '; '], ['\uff1a', ': '], ['\uff0c', ', ']];
function full(part, depth) {
  const t = exact(part);
  if (t !== undefined && !CJK.test(t)) return t;
  return compose(part, depth + 1);
}
// Two ways the designer glues pieces: "label：text" (the mark ends the first piece) and "text" + "（why）" + "。more"
// (the mark starts the next piece). Both are tried at every mark, left to right.
const STARTS = ['\u3002', '\uff08', '\uff0c', '\uff1a', '\uff1b'];
function compose(key, depth = 0) {
  if (depth > 3) return undefined;
  for (const [sep, en] of SEPS) {
    for (let i = key.indexOf(sep); i > 0 && i < key.length - 1; i = key.indexOf(sep, i + 1)) {
      const head = full(key.slice(0, i).trim(), depth) ?? full(key.slice(0, i + 1).trim(), depth);
      if (head === undefined) continue;
      const tail = full(key.slice(i + 1).trim(), depth);
      if (tail === undefined) continue;
      return head.replace(/[\s.;:,]+$/, '') + en + tail;
    }
  }
  for (const sep of STARTS) {
    for (let i = key.indexOf(sep); i > 0 && i < key.length - 1; i = key.indexOf(sep, i + 1)) {
      const head = full(key.slice(0, i).trim(), depth);
      if (head === undefined) continue;
      const tail = full(key.slice(i), depth);
      if (tail === undefined) continue;
      return (head + tail).replace(/\s{2,}/g, ' ');
    }
  }
  return undefined;
}
function exact(key) {
  const k = key.replace(/\s+/g, ' ').trim();
  return STATIC[k] ?? RUNS[k] ?? fromPattern(k) ?? QPIECES[k];
}

function fromPattern(key) {
  for (const p of PATTERNS) {
    if (!key.includes(p.anchor)) continue;
    const m = p.re.exec(key);
    if (!m) continue;
    return p.en.replace(/\{(\d+)\}/g, (_, n) => {
      const at = p.order.indexOf(+n);
      const v = at >= 0 ? m[at + 1] : '';
      return CJK.test(v) ? tr(v) : v;
    });
  }
  return undefined;
}

// Spacing after gluing pieces: drop the space before punctuation only when the punctuation ends a word
// ("ready ." -> "ready." but "supports .onnx" stays), and after an opening bracket. (Bug found 8 Dec by a translator.)
function tidy(s) {
  return s.replace(/\s{2,}/g, ' ').replace(/\s+([,.;:!?)])(?=\s|$)/g, '$1').replace(/\(\s+/g, '(').trim();
}

// Longest known Chinese pieces first, inside one run of Chinese.
function splitRun(run) {
  const out = [];
  let i = 0, known = true;
  while (i < run.length) {
    let hit = null;
    for (let L = Math.min(24, run.length - i); L >= 1; L--) {
      const piece = run.slice(i, i + L);
      const en = STATIC[piece] ?? RUNS[piece];
      if (en !== undefined) { hit = [piece, en]; break; }
      if (L === 1 && PUNCT[piece] !== undefined) { hit = [piece, PUNCT[piece]]; break; }
    }
    if (hit) { out.push(hit[1]); i += hit[0].length; }
    else { out.push(run[i]); i += 1; known = false; }
  }
  return [tidy(out.join(' ')), known];
}

function byPieces(key) {
  let complete = true;
  const out = key.replace(RUN, (run) => {
    if (!CJK.test(run)) return run.split('').map((c) => PUNCT[c] ?? c).join('');
    const en = STATIC[run] ?? RUNS[run];
    if (en !== undefined) return ` ${en} `;
    const [txt, ok] = splitRun(run);
    if (!ok) complete = false;
    return ` ${txt} `;
  });
  return [tidy(out), complete];
}

function one(line) {
  if (!CJK.test(line)) return line;
  const lead = line.match(/^\s*/)[0], trail = line.match(/\s*$/)[0];
  const key = line.replace(/\s+/g, ' ').trim();
  let en = exact(key);
  if (en === undefined || CJK.test(en)) en = compose(key);
  if (en === undefined) {
    const [txt, complete] = byPieces(key);
    missing.set(key, complete ? 'partial' : 'none');
    // Pieces that don't all resolve read as word salad ("Sit Stand Press Target Pose replied 放"); a fluent wrong
    // instruction is worse than the designer's own words, so then the original is shown. (8 Dec review.)
    en = complete ? txt : line.trim();
  }
  return lead + en + trail;
}

export function tr(text) {
  if (!ready || typeof text !== 'string' || !CJK.test(text)) return text;
  const hit = cache.get(text);
  if (hit !== undefined) return hit;
  // A paragraph written over several source lines is one text node with newlines, and one dictionary entry (the
  // extractor joins its lines). Try it whole first; only messages built line by line (confirm boxes) go per line.
  let out;
  if (text.includes('\n')) {
    const whole = exact(text);
    out = whole !== undefined && !CJK.test(whole) ? text.match(/^\s*/)[0] + whole + text.match(/\s*$/)[0]
      : text.split('\n').map(one).join('\n');
  } else out = one(text);
  if (cache.size > 20000) cache.clear();
  cache.set(text, out);
  return out;
}

export function missingList() { return [...missing.entries()].map(([text, kind]) => ({ text, kind })); }
export function hasChinese(s) { return typeof s === 'string' && CJK.test(s); }
