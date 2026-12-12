// Our Duck Studio start-up (added 2026-12-08 per Dhruv). Imported first by app.js, before anything renders.
// Owns: the language choice and the English display layer (i18n.js) for everything on screen:
//   - Preact text and the attributes people read (title, placeholder, aria-label, alt, label)  -> options.vnode
//   - text the designer's code writes into the page directly (3D labels, SVG, innerHTML)        -> MutationObserver
//   - the browser's own confirm / alert boxes (Studio asks "are you holding it?" this way)     -> wrapped
//   - emoji: replaced by nothing (the words next to them carry the meaning; our icons are SVG)
// Language: English by default; "中文" in the top bar switches back to the designer's original text.
import { options } from '../vendor/preact-htm.module.js';
import { load, tr, missingList } from './i18n.js';
import { installTheme } from './theme.js';
import { fixVNode, ATTRS } from './vnode.js';

installTheme();     // our look first: dark by default (theme.js), before anything renders

const KEY = 'ours.lang';
function stored() { try { return localStorage.getItem(KEY); } catch { return null; } }
export const LANG = stored() === 'zh' ? 'zh' : 'en';
export function setLang(lang) {
  try { localStorage.setItem(KEY, lang); } catch { /* private window: stays for this visit only */ }
  location.reload();
}

const EMOJI = /[\u{1F300}-\u{1FAFF}\u{2600}-\u{26FF}\u{2B50}\u{23E9}-\u{23FA}️]/gu;
const HAS_EMOJI = /[\u{1F300}-\u{1FAFF}\u{2600}-\u{26FF}\u{2B50}\u{23E9}-\u{23FA}️]/u;   // no g flag: .test() must not keep state
const KEEP = new Set(['✓', '✗']);     // ✓ ✗ are plain marks, not emoji
function clean(s) { return s.replace(EMOJI, (c) => (KEEP.has(c) ? c : '')).replace(/^\s+$/, ''); }

function show(s) {
  if (typeof s !== 'string') return s;
  return tr(HAS_EMOJI.test(s) ? clean(s) : s);
}

let installed = false;
async function install() {
  let dict;
  // First render (Go limp included) waits for this, so it is capped: after 2.5 s the page starts with the original
  // text rather than wait. (8 Dec review: no timeout before.)
  try {
    const ctl = new AbortController();
    const timer = setTimeout(() => ctl.abort(), 2500);
    const res = await fetch(new URL('./en.json', import.meta.url), { cache: 'no-cache', signal: ctl.signal });
    dict = await res.json();
    clearTimeout(timer);
  } catch (e) {
    console.warn('[ours] English dictionary did not load in time; showing the original text', e);
    return;
  }
  load(dict);
  installed = true;

  const prev = options.vnode;
  options.vnode = (v) => {
    fixVNode(v, show);
    if (prev) prev(v);
  };

  const oc = window.confirm.bind(window), oa = window.alert.bind(window), op = window.prompt.bind(window);
  window.confirm = (m) => oc(show(String(m ?? '')));
  window.alert = (m) => oa(show(String(m ?? '')));
  window.prompt = (m, d) => op(show(String(m ?? '')), d);

  const fixNode = (n) => {
    if (n.nodeType === 3) {
      const t = n.data; const s = show(t);
      if (s !== t) n.data = s;
    } else if (n.nodeType === 1) {
      if (n.tagName === 'SCRIPT' || n.tagName === 'STYLE' || n.isContentEditable) return;
      for (const a of ATTRS) { const v = n.getAttribute && n.getAttribute(a); if (v) { const s = show(v); if (s !== v) n.setAttribute(a, s); } }
      for (const c of n.childNodes) fixNode(c);
    }
  };
  const mo = new MutationObserver((list) => {
    for (const m of list) {
      if (m.type === 'characterData') fixNode(m.target);
      else if (m.type === 'attributes') fixNode(m.target);
      else for (const n of m.addedNodes) fixNode(n);
    }
  });
  const start = () => { fixNode(document.body); mo.observe(document.documentElement, { subtree: true, childList: true, characterData: true, attributes: true, attributeFilter: ATTRS }); };
  if (document.body) start(); else addEventListener('DOMContentLoaded', start, { once: true });
  document.documentElement.lang = 'en';
}

if (LANG === 'en') await install();
// For our own checks (ours-tools): what the page showed that the dictionary did not know.
window.__oursMissing = () => missingList();
// The tab title: Studio writes "<duck> · Microduck Studio"; ours says Our Duck.
new MutationObserver(() => { if (document.title.includes('Microduck Studio')) document.title = document.title.replace('Microduck Studio', 'Our Duck'); })
  .observe(document.querySelector('title') || document.head, { childList: true, characterData: true, subtree: true });
export function englishOn() { return installed; }
