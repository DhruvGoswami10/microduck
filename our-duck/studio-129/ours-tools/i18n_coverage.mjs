// English coverage of every string Studio can show (added 2026-12-08 per Dhruv).
//   node ours-tools/i18n_coverage.mjs        -> counts + the strings that still show Chinese; exit 1 if any
// Inputs: web/ours/en.json (the dictionary) and ours-tools/strings/*.json (extract_strings.py output).
// Patterns are checked with sample values filled in (numbers and plain words), the way the page builds them.
import { readFileSync, readdirSync } from 'node:fs';
import { load, tr, missingList } from '../web/ours/i18n.js';
const here = new URL('.', import.meta.url);
load(JSON.parse(readFileSync(new URL('../web/ours/en.json', here), 'utf8')));
const CJK = /[㐀-鿿豈-﫿]/;
let n = 0, bad = [];
for (const f of readdirSync(new URL('strings/', here))) {
  const d = JSON.parse(readFileSync(new URL('strings/' + f, here), 'utf8'));
  for (const s of d.static) { n++; const o = tr(s); if (CJK.test(o)) bad.push([d.file, s, o]); }
  for (const p of d.patterns) {
    n++;
    const s = p.replace(/\{(\d+)\}/g, (_, k) => ['12', 'abc', '3.5', 'x'][k % 4]);
    const o = tr(s); if (CJK.test(o)) bad.push([d.file, s, o]);
  }
}
const partial = missingList().filter((m) => m.kind === 'partial').length;
console.log(`strings checked: ${n}; still showing Chinese: ${bad.length}; built from pieces: ${partial}`);
for (const [f, s, o] of bad.slice(0, 40)) console.log(` ${f}: ${s}  ->  ${o}`);
process.exit(bad.length ? 1 : 0);
