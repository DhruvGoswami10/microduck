// Our Duck Studio ui2: the Logs page (added 2026-12-08 per Dhruv: his canvas, artboard "Logs").
// Layout is his; the data and behaviour stay the designer's: /api/logs?limit=300 plus the live 'log' messages on the
// link, the category filter (compares the raw category names, never the translated words), "only warnings and
// errors", Copy, and the diagnostics bundle (/api/diag).
// Repeats: the server (studio/log.py) already merges a line repeated within a minute and later writes a note saying
// how many more times it came. That stays the only merging; this page just shows the note's count on the line it
// counts (×N) instead of as a line of its own.
import { html, useState, useEffect } from '../../vendor/preact-htm.module.js';
import { tr } from '../i18n.js';
import { englishOn } from '../boot.js';
import { copyText } from './shell.js';

const MERGED = /^（上一条「([\s\S]*)」在 1 分钟内又出现了 (\d+) 次，已合并）$/;

// oldest-first entries -> lines, with each merge note folded into the line it counts
export function foldRepeats(items) {
  const lines = [];
  for (const e of items) {
    const m = typeof e?.msg === 'string' ? e.msg.match(MERGED) : null;
    if (m) {
      let hit = null;
      for (let i = lines.length - 1; i >= 0 && !hit; i--) {
        const l = lines[i];
        if (l.cat === e.cat && l.level === e.level && l.msg === m[1]) hit = l;
      }
      if (hit) { hit.times = (hit.times || 1) + Number(m[2]); continue; }
    }
    lines.push({ ...e });
  }
  return lines;
}

const clock = (e) => (typeof e.ts === 'number' ? new Date(e.ts * 1000).toLocaleTimeString('en-GB', { hour12: false }) : e.t || '');

function copyLine(e, en) {
  const t = en ? tr : (s) => s;
  const bits = [`${clock(e)} [${t(e.cat)}]${e.level === 'info' ? '' : `[${e.level}]`} ${t(e.msg)}${e.times > 1 ? ` (×${e.times})` : ''}`];
  if (e.step) bits.push(en ? `${e.level === 'info' ? 'Step' : 'Stuck at'}: ${t(e.step)}` : `${e.level === 'info' ? '步骤' : '卡在'}：${e.step}`);
  if (e.raw) bits.push(en ? `Original text: ${t(e.raw)}` : `原文：${e.raw}`);
  if (e.hint) bits.push(en ? `Tip: ${t(e.hint)}` : `建议：${e.hint}`);
  return bits.join(' · ');
}

const triangle = (level) => html`<svg class=${'ui2-i ui2-log-icon ' + level} viewBox="0 0 24 24" role="img" aria-label=${level === 'error' ? 'Error' : 'Warning'}><path d="M12 4 2.5 20h19z"></path><path d="M12 10v5M12 17.5h.01"></path></svg>`;

export function Ui2Logs({ api, link }) {
  const [items, setItems] = useState([]);
  const [onlyBad, setOnlyBad] = useState(false);
  const [cat, setCat] = useState('');
  const [said, setSaid] = useState('');
  useEffect(() => {
    api('/api/logs?limit=300').then((r) => setItems(r.items || []));
    return link.on((m) => { if (m.t === 'log') setItems((xs) => [...xs.slice(-499), m.entry]); });
  }, []);
  const lines = foldRepeats(items);
  const cats = [...new Set(lines.map((e) => e.cat))];
  const shown = lines.filter((e) => (!onlyBad || e.level !== 'info') && (!cat || e.cat === cat));
  const warns = shown.filter((e) => e.level === 'warn').length;
  const errors = shown.filter((e) => e.level === 'error').length;
  const copy = async () => {
    const ok = await copyText(shown.map((e) => copyLine(e, englishOn())).join('\n'));
    setSaid(ok ? 'Copied' : 'Copy failed');
    setTimeout(() => setSaid(''), 2000);
  };
  const chip = (value, label, count) => html`<button type="button" role="radio" class="ui2-chip" aria-checked=${cat === value ? 'true' : 'false'}
    onClick=${() => setCat(value)}>${label}<span class="ui2-chip-n">${count}</span></button>`;
  return html`<div class="ui2-page ui2-logs" data-ours-theme="keep">
    <div class="ui2-page-head">
      <div><h1 class="ui2-h1">Logs</h1><p>What Studio and the duck did, newest first.</p></div>
      <button type="button" class="ui2-btn" onClick=${copy} disabled=${!shown.length}>${said || 'Copy'}</button>
      <a class="ui2-btn primary logs-export" href="/api/diag" title="Includes the duck's serial number and LAN IP">Export diagnostics bundle</a>
    </div>

    <section class="ui2-filters" aria-label="Filters">
      <div class="ui2-chips" role="radiogroup" aria-label="Category">
        ${chip('', 'All', lines.length)}
        ${cats.map((c) => chip(c, c, lines.filter((e) => e.cat === c).length))}
      </div>
      <button type="button" class="ui2-switch" role="switch" aria-checked=${onlyBad ? 'true' : 'false'} onClick=${() => setOnlyBad((v) => !v)}>
        <span class="track" aria-hidden="true"></span>Only warnings and errors</button>
    </section>

    <section class="ui2-log" aria-label="Log entries">
      <div class="ui2-log-head"><h2 class="ui2-h2">Entries</h2>
        <span class="ui2-small" aria-live="polite">${shown.length} of ${lines.length} entries · ${warns} ${warns === 1 ? 'warning' : 'warnings'}${errors ? ` · ${errors} ${errors === 1 ? 'error' : 'errors'}` : ''}</span></div>
      ${shown.slice().reverse().map((e) => html`<div key=${e.n} class=${'ui2-log-row' + (e.level !== 'info' ? ' bad' : '')}>
        <span class="ui2-log-t">${clock(e)}</span>
        <span class="ui2-log-cat">${e.cat}</span>
        <span class="ui2-log-mark">${e.level !== 'info' ? triangle(e.level) : null}</span>
        <div class="ui2-log-text"><span>${e.msg}</span>
          ${e.step || e.raw || e.hint ? html`<span class="ui2-log-sub">${e.step ? html`${e.level === 'info' ? 'Step' : 'Stuck at'}: ${e.step}` : null}${e.raw ? html`${e.step ? ' · ' : ''}Original text: ${e.raw}` : null}${e.hint ? html`${e.step || e.raw ? ' · ' : ''}Tip: ${e.hint}` : null}</span>` : null}
        </div>
        ${e.times > 1 ? html`<span class="ui2-log-rep" title=${`Came ${e.times} times within a minute; the repeats were merged`}>×${e.times}</span>` : null}
      </div>`)}
      ${!shown.length ? html`<p class="ui2-log-empty">${lines.length ? 'No entries match these filters.' : 'No log entries yet.'}</p>` : null}
    </section>

    <p class="ui2-small">Repeats within a minute are merged into one line with a count. Export the diagnostics bundle when you ask for help in the group.</p>
  </div>`;
}
