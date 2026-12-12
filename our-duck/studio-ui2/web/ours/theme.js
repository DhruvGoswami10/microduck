// Our Duck theme (added 2026-12-08 per Dhruv: our look; dark by default with a light switch, like his other tools).
//
// The designer's pages hard-code light colours in many places: six stylesheets, CSS strings injected from JS,
// inline styles and SVG fills. Instead of editing every one of his files, this module owns the dark theme:
// when the theme is dark it rewrites every colour as it arrives in the page:
//   neutral colours (greys, white, black)  -> lightness turned around (white cards -> graphite, black text -> light)
//   coloured text                           -> made light enough to read on dark
//   pale tinted panels                      -> deep tints of the same hue
//   strong colours (red stop, blue links)   -> kept
//   shadows                                 -> kept black
// ours.css is never rewritten: it sets our tokens and the few places that need a hand-picked colour.
// "Light" in the side bar turns all of this off: the designer's own colours, with our brand on top.

const KEY = 'ours.theme';
function stored() { try { return localStorage.getItem(KEY); } catch { return null; } }
export const THEME = stored() === 'light' ? 'light' : 'dark';
export function setTheme(t) {
  try { localStorage.setItem(KEY, t); } catch { /* stays for this visit only */ }
  location.reload();
}

// ---------------------------------------------------------------- colour maths
function hsl(r, g, b) {
  r /= 255; g /= 255; b /= 255;
  const mx = Math.max(r, g, b), mn = Math.min(r, g, b), l = (mx + mn) / 2;
  if (mx === mn) return [0, 0, l];
  const d = mx - mn, s = l > 0.5 ? d / (2 - mx - mn) : d / (mx + mn);
  let h = mx === r ? (g - b) / d + (g < b ? 6 : 0) : mx === g ? (b - r) / d + 2 : (r - g) / d + 4;
  return [h * 60, s, l];
}
function rgb(h, s, l) {
  const k = (n) => (n + h / 30) % 12, a = s * Math.min(l, 1 - l);
  const f = (n) => l - a * Math.max(-1, Math.min(k(n) - 3, Math.min(9 - k(n), 1)));
  return [Math.round(f(0) * 255), Math.round(f(8) * 255), Math.round(f(4) * 255)];
}
const NAMED = { white: [255, 255, 255], black: [0, 0, 0] };

function mapRGBA(r, g, b, a, role) {
  if (role === 'shadow') return [r, g, b, a];
  const [h, s, l] = hsl(r, g, b);
  let L = l, S = s;
  if (s < 0.14 || l > 0.97 || l < 0.03) {
    // neutral: turn lightness around, compressed so white -> graphite (not pure black), black -> soft white
    L = 0.115 + 0.8 * (1 - l);
    S = Math.min(s, 0.06);
    return [...rgb(h, S, L), a];
  }
  if (role === 'text') {
    if (l < 0.62) L = 0.62 + (l - 0.2) * 0.25;
  } else if (role === 'bg') {
    if (l > 0.84) { L = 0.13 + (1 - l) * 0.9; S = Math.min(s, 0.45); }
  } else if (role === 'line') {
    if (l > 0.8) { L = 0.26; S = Math.min(s, 0.3); }
  }
  return [...rgb(h, S, Math.max(0, Math.min(1, L))), a];
}

const COLOR = /#[0-9a-fA-F]{8}\b|#[0-9a-fA-F]{6}\b|#[0-9a-fA-F]{3,4}\b|rgba?\([^)]*\)|\b(?:white|black)\b/g;
function parse(c) {
  if (c[0] === '#') {
    let h = c.slice(1);
    if (h.length <= 4) h = h.split('').map((x) => x + x).join('');
    const n = parseInt(h.slice(0, 6), 16);
    return [(n >> 16) & 255, (n >> 8) & 255, n & 255, h.length === 8 ? parseInt(h.slice(6), 16) / 255 : 1];
  }
  if (NAMED[c]) return [...NAMED[c], 1];
  const p = c.replace(/rgba?\(|\)/g, '').split(/[\s,/]+/).filter(Boolean).map((x) => (x.endsWith('%') ? parseFloat(x) * 2.55 : parseFloat(x)));
  return [p[0], p[1], p[2], p.length > 3 ? (String(c).includes('%') && p[3] > 1 ? p[3] / 255 : p[3]) : 1];
}
const cache = new Map();
export function mapColors(value, role) {
  if (!value || typeof value !== 'string') return value;
  return value.replace(COLOR, (c) => {
    const k = role + c;
    let out = cache.get(k);
    if (out === undefined) {
      const [r, g, b, a] = parse(c);
      if ([r, g, b, a].some((x) => Number.isNaN(x))) { out = c; } else {
        const [R, G, B, A] = mapRGBA(r, g, b, a, role);
        out = A >= 1 ? `rgb(${R}, ${G}, ${B})` : `rgba(${R}, ${G}, ${B}, ${+A.toFixed(3)})`;
      }
      cache.set(k, out);
    }
    return out;
  });
}

function roleOf(prop) {
  if (prop === 'color' || prop === 'caret-color' || prop === '-webkit-text-fill-color' || prop === 'text-decoration-color') return 'text';
  if (prop.includes('shadow')) return 'shadow';
  if (prop.startsWith('border') || prop.startsWith('outline') || prop === 'column-rule-color' || prop === 'stroke') return 'line';
  if (prop.startsWith('--')) {
    if (/text|link|fg|ink|label/.test(prop)) return 'text';
    if (/edge|line|border|rule/.test(prop)) return 'line';
    if (/shadow/.test(prop)) return 'shadow';
    return 'bg';
  }
  return 'bg';
}

// ---------------------------------------------------------------- stylesheets
const done = new WeakSet();
function fixRules(rules) {
  for (const rule of rules) {
    if (rule.cssRules && !rule.style) { fixRules(rule.cssRules); continue; }
    if (rule.cssRules) fixRules(rule.cssRules);
    const st = rule.style;
    if (!st) continue;
    for (let i = 0; i < st.length; i++) {
      const prop = st[i];
      const v = st.getPropertyValue(prop);
      if (!v || !/#|rgb|white|black/.test(v)) continue;
      const nv = mapColors(v, roleOf(prop));
      if (nv !== v) st.setProperty(prop, nv, st.getPropertyPriority(prop));
    }
  }
}
function fixSheet(sheet) {
  if (!sheet || done.has(sheet)) return;
  const owner = sheet.ownerNode;
  // ours.css and the ui2 sheets set their own colours for both themes (ui2 added 2026-12-08 per Dhruv): never rewritten
  if (owner && (owner.dataset?.ours === 'keep' || /\/ours\/(ours\.css|ui2\/)/.test(owner.href || ''))) { done.add(sheet); return; }
  try { fixRules(sheet.cssRules); done.add(sheet); } catch { /* not loaded yet or cross-origin: retried on load */ }
}
function fixAllSheets() { for (const s of document.styleSheets) fixSheet(s); }

// ---------------------------------------------------------------- inline styles and SVG
const SVG_ATTR = ['fill', 'stroke', 'stop-color', 'flood-color'];
// What we wrote last, per element and attribute: our own write fires the observer again, and the colour mapping
// is not idempotent (dark mapped again turns light), so a value we wrote is never mapped twice.
// (Bug found 8 Dec: without this the page froze, flipping inline colours forever.)
const written = new WeakMap();
function mine(el, key, value) { const w = written.get(el); return !!w && w[key] === value; }
function remember(el, key, value) { const w = written.get(el) || {}; w[key] = value; written.set(el, w); }
// Hard stop: an element recoloured more than 40 times in 2 s is left alone from then on (a loop we did not
// foresee can slow one widget's colours, never freeze the page).
const budget = new WeakMap();
function overBudget(el) {
  const now = performance.now(), b = budget.get(el) || { t: now, n: 0, off: false };
  if (b.off) return true;
  if (now - b.t > 2000) { b.t = now; b.n = 0; }
  b.n += 1;
  if (b.n > 40) { b.off = true; console.warn('[ours] theme: stopped recolouring an element that keeps changing', el); }
  budget.set(el, b);
  return b.off;
}

function fixElement(el, deep = true) {
  if (el.nodeType !== 1) return;
  if (el.tagName === 'STYLE') { if (el.sheet) fixSheet(el.sheet); else el.addEventListener('load', () => fixSheet(el.sheet), { once: true }); return; }
  if (el.tagName === 'LINK' && el.rel === 'stylesheet') { el.addEventListener('load', () => fixSheet(el.sheet), { once: true }); fixSheet(el.sheet); return; }
  if (el.closest && el.closest('[data-ours-theme="keep"]')) return;
  if (overBudget(el)) return;
  const s = el.getAttribute('style');
  if (s && /#|rgb|white|black/.test(s)) {
    // per property: a value we wrote is skipped, so a later change to another property (Preact updating a width)
    // never maps our colours a second time
    const st = el.style;
    for (let i = 0; i < st.length; i++) {
      const prop = st[i], v = st.getPropertyValue(prop);
      if (!/#|rgb|white|black/.test(v) || mine(el, 'css:' + prop, v)) continue;
      const nv = mapColors(v, roleOf(prop));
      if (nv !== v) st.setProperty(prop, nv, st.getPropertyPriority(prop));
      remember(el, 'css:' + prop, st.getPropertyValue(prop));
    }
  }
  if (el.namespaceURI === 'http://www.w3.org/2000/svg') {
    for (const a of SVG_ATTR) {
      const v = el.getAttribute(a);
      if (v && /#|rgb|white|black/.test(v) && !mine(el, a, v)) {
        const nv = mapColors(v, a === 'stroke' ? 'line' : 'bg');
        if (nv !== v) el.setAttribute(a, nv);
        remember(el, a, nv);
      }
    }
  }
  if (deep) for (const c of el.children) fixElement(c, true);
}

export function installTheme() {
  document.documentElement.dataset.theme = THEME;
  document.documentElement.dataset.ui2Theme = THEME;     // ui2 tokens (tokens.css) follow the same switch (2026-12-08 per Dhruv)
  if (THEME !== 'dark') return;
  document.documentElement.style.colorScheme = 'dark';
  fixAllSheets();
  for (const l of document.querySelectorAll('link[rel="stylesheet"]')) l.addEventListener('load', () => fixSheet(l.sheet), { once: true });
  const mo = new MutationObserver((list) => {
    for (const m of list) {
      if (m.type === 'attributes') fixElement(m.target, false);   // only this element: an attribute changed
      else if (m.target.tagName === 'STYLE') fixSheet(m.target.sheet);   // CSS text set after the <style> was added: new sheet
      else for (const n of m.addedNodes) fixElement(n);
    }
  });
  mo.observe(document.documentElement, { subtree: true, childList: true, attributes: true, attributeFilter: ['style', ...SVG_ATTR] });
  if (document.body) fixElement(document.body);
  addEventListener('load', fixAllSheets, { once: true });
}
