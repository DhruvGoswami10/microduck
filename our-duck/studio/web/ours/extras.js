// Our Duck extras on top of Studio's pages (added 2026-12-08 per Dhruv). Plain English text: these are ours,
// not the designer's, so they are not in the translation dictionary.
//   OursNavExtras  - "Open on phone" (QR codes) and the English / 中文 switch, in the side bar
//   OursBanner     - a banner when this is the demo on a computer, not the duck
//   OursLevelCard  - Level check on the IMU page: is the IMU tilted, or is it the legs?
// Nothing here changes the duck. The Level card only measures (8 Dec: writing a corrected mount goes through
// Studio's step 3, which rewrites the whole calibration file and restarts robotd; we do that together, not from here).
import { html, useState, useEffect } from '../vendor/preact-htm.module.js';
import { LANG, setLang } from './boot.js';
import { THEME, setTheme } from './theme.js';

let csrfP = null;
function csrf() {
  if (!csrfP) csrfP = fetch('/api/session', { cache: 'no-store' }).then((r) => r.json()).then((j) => j.csrf).catch(() => { csrfP = null; return ''; });
  return csrfP;
}
async function getJSON(url) {
  const r = await fetch(url, { cache: 'no-store' });
  return r.json();
}
async function postJSON(url, body) {
  const r = await fetch(url, { method: 'POST', cache: 'no-store', headers: { 'content-type': 'application/json', 'x-csrf': await csrf() }, body: JSON.stringify(body || {}) });
  return r.json();
}

const I = {
  phone: html`<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><rect x="6" y="2.5" width="12" height="19" rx="2.5"/><path d="M10.5 18.5h3"/></svg>`,
  globe: html`<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" aria-hidden="true"><circle cx="12" cy="12" r="9"/><path d="M3 12h18M12 3c2.8 3.2 2.8 14.8 0 18M12 3c-2.8 3.2-2.8 14.8 0 18"/></svg>`,
  sun: html`<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" aria-hidden="true"><circle cx="12" cy="12" r="4"/><path d="M12 2.5v2M12 19.5v2M4.6 4.6l1.4 1.4M18 18l1.4 1.4M2.5 12h2M19.5 12h2M4.6 19.4L6 18M18 6l1.4-1.4"/></svg>`,
  moon: html`<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M20 14.5A8 8 0 0 1 9.5 4a8 8 0 1 0 10.5 10.5z"/></svg>`,
  level: html`<svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" aria-hidden="true"><rect x="2.5" y="8" width="19" height="8" rx="2"/><circle cx="12" cy="12" r="2"/><path d="M8 8v8M16 8v8"/></svg>`,
};

function QrModal({ onClose }) {
  const phone = `${location.origin}/m`;
  const here = location.href;
  const cards = [['Phone controller', phone, 'Drive and watch the duck from your phone.'], ['This page', here, 'The same page you are on, on your phone.']];
  return html`<div class="ours-modal" role="dialog" aria-modal="true" aria-label="Open on your phone" onClick=${(e) => { if (e.target === e.currentTarget) onClose(); }}>
    <div class="ours-modal-card">
      <h2>Open on your phone</h2>
      <p class="ours-muted">Your phone must be on the same Wi-Fi as the duck (or on the duck's hotspot). Point the phone camera at a code.</p>
      <div class="ours-qr-row">
        ${cards.map(([t, url, sub]) => html`<figure class="ours-qr">
          <img alt=${`QR code: ${t}`} src=${`/api/ours/qr.svg?text=${encodeURIComponent(url)}`} width="180" height="180" />
          <figcaption><b>${t}</b><span>${sub}</span><code>${url}</code></figcaption></figure>`)}
      </div>
      <div class="ours-modal-actions"><button class="btn-dark" onClick=${onClose}>Done</button></div>
    </div></div>`;
}

export function OursNavExtras() {
  const [qr, setQr] = useState(false);
  return html`<div class="ours-nav-extras">
    <button type="button" class="nav-item ours-nav-btn" onClick=${() => setQr(true)}>${I.phone}<span>Open on phone</span></button>
    <button type="button" class="nav-item ours-nav-btn" onClick=${() => setLang(LANG === 'en' ? 'zh' : 'en')}
      title=${LANG === 'en' ? 'Show the designer’s original Chinese text' : 'Show English'}>${I.globe}<span>${LANG === 'en' ? 'Chinese text' : 'English'}</span></button>
    <button type="button" class="nav-item ours-nav-btn" onClick=${() => setTheme(THEME === 'dark' ? 'light' : 'dark')}>${THEME === 'dark' ? I.sun : I.moon}<span>${THEME === 'dark' ? 'Light mode' : 'Dark mode'}</span></button>
    ${qr ? html`<${QrModal} onClose=${() => setQr(false)} />` : null}
  </div>`;
}

export function OursBanner() {
  const [info, setInfo] = useState(null);
  useEffect(() => { getJSON('/api/ours/info').then(setInfo).catch(() => setInfo(null)); }, []);
  if (!info?.demo) return null;
  return html`<div class="ours-banner" role="status"><b>Demo</b><span>${info.demo}. Buttons work on a pretend duck; nothing here moves your real duck.</span></div>`;
}

const fmt = (v) => (typeof v === 'number' ? `${v >= 0 ? '+' : ''}${v.toFixed(1)}°` : '—');

export function OursLevelCard({ link, imu }) {
  const [sum, setSum] = useState(null);
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState(null);
  const load = () => getJSON('/api/ours/level').then((j) => { if (j.ok) setSum(j); }).catch(() => {});
  useEffect(() => { load(); }, []);

  const measure = async () => {
    setBusy(true); setMsg(null);
    try {
      const j = await postJSON('/api/ours/level/stand', { seconds: 6 });
      if (!j.ok) setMsg({ bad: true, text: j.error || 'Did not work' });
      else { setSum(j); if (j.stand?.say) setMsg({ bad: true, text: j.stand.say }); }
    } catch (e) { setMsg({ bad: true, text: `No answer from the duck (${e.message || e})` }); }
    setBusy(false);
  };
  const clear = async () => { const j = await postJSON('/api/ours/level/clear'); if (j.ok) { setSum(j); setMsg(null); } };
  const rows = sum?.stands || [];
  return html`<section class="board ours-level" aria-labelledby="ours-level-h">
    <header class="ours-level-head">${I.level}<div><h2 id="ours-level-h">Level check</h2>
      <p class="ours-muted">Is the IMU tilted, or is it the legs? This takes the legs out first, so only a real IMU error gets fixed.</p></div></header>
    <ol class="ours-steps">
      <li>Duck on a flat, hard floor, standing (HOME, or walking with no command). Hands off.</li>
      <li>Press <b>Check this stand</b> and wait 6 s.</li>
      <li>Lift the duck, put it down again, check again. Three stands must agree within ${sum?.agree_deg ?? 0.7}°.</li>
    </ol>
    <div class="ours-row">
      <button class="btn-dark" disabled=${busy} onClick=${measure}>${busy ? 'Measuring… keep still' : 'Check this stand'}</button>
      <button class="btn-light" disabled=${busy || !rows.length} onClick=${clear}>Clear</button>
    </div>
    ${msg ? html`<p class=${msg.bad ? 'ours-bad' : 'ours-good'}>${msg.text}</p>` : null}
    ${rows.length ? html`<table class="ours-table"><thead><tr><th>Stand</th><th>IMU reads</th><th>Legs explain</th><th>IMU error</th><th></th></tr></thead>
      <tbody>${rows.map((r, i) => html`<tr class=${r.counted === false ? 'ours-dim' : ''}><td>${i + 1}</td>
        <td>${fmt(r.measured?.[0])} / ${fmt(r.measured?.[1])}</td>
        <td>${fmt(r.expected?.[0])} / ${fmt(r.expected?.[1])}</td>
        <td><b>${fmt(r.bias?.[0])} / ${fmt(r.bias?.[1])}</b></td>
        <td class="ours-small">${r.counted === false ? 'not counted: no lift before it' : 'counted'}</td></tr>`)}</tbody></table>
      <p class="ours-muted ours-small">Numbers are nose-down / right-down, in degrees.</p>` : null}
    ${sum?.say ? html`<p class=${sum.agreed ? (sum.verdict === 'ok' ? 'ours-good' : 'ours-warn') : 'ours-muted'}>${sum.say}</p>` : null}
    ${sum?.agreed && sum.verdict === 'fix' && sum.new_mount_wxyz ? html`<p class="ours-muted ours-small">Corrected mount for robotd:
      [${(sum.current_mount_wxyz || []).map((v) => v.toFixed(4)).join(', ')}] \u2192 [${sum.new_mount_wxyz.map((v) => v.toFixed(4)).join(', ')}].
      Nothing is written from this page: we write it together, with the duck held, and robotd checks it itself.</p>` : null}
    <details class="ours-small"><summary>Why not just Studio's standing calibration?</summary>
      <p>Studio's standing calibration assumes the body is level at HOME. Any tilt it sees while standing, including tilt that comes from the legs (joint zeros), goes into the IMU direction. Over 5° it asks you to confirm. This check works out the body tilt the legs cause first (the designer's own method, with your duck's real joint angles), so only the IMU's own error is corrected.</p></details>
  </section>`;
}

// ---------------------------------------------------------------- our home card (top of the overview)
// Heat: the designer warns from 80 °C. On 7 Dec Dhruv's duck wobbled at 85-86 °C and then could not stand or walk.
const HOT_WARN_C = 80, HOT_WOBBLE_C = 84;

function chip(text, kind) { return html`<span class=${'ours-chip ' + (kind || '')}>${text}</span>`; }

export function OursHome({ st, live, name }) {
  const [lvl, setLvl] = useState(null);
  useEffect(() => { getJSON('/api/ours/level').then((j) => { if (j.ok) setLvl(j); }).catch(() => {}); }, []);
  const connected = !!(live && st?.robotd_ok);
  const b = st?.battery || {}, cpu = st?.cpu || {}, rows = st?.onboarding?.rows || [];
  const doneSteps = rows.filter((r) => r.state === 'ok' || r.state === 'skip').length;
  const c = typeof cpu.c === 'number' ? Math.round(cpu.c) : null;
  const heat = c == null ? null : c >= HOT_WOBBLE_C ? 'bad' : c >= HOT_WARN_C ? 'warn' : 'ok';
  const level = !lvl ? 'Not checked yet' : lvl.agreed ? (lvl.verdict === 'ok' ? 'Level: fine' : 'IMU off: fix together')
    : `${(lvl.stands || []).length} of 3 stands`;
  return html`<section class="board ours-home" aria-label="Your duck">
    <div class="ours-home-photo" role="img" aria-label="Your duck"><div class="ours-home-name">
      <span class=${'ours-dot ' + (connected ? 'on' : 'off')}></span><b>${name || 'Your duck'}</b></div></div>
    <div class="ours-home-body">
      <div class="ours-chips">
        ${chip(connected ? 'Connected' : 'Not connected', connected ? 'ok' : 'bad')}
        ${st?.mode ? chip(st.mode === 'motion' ? 'Motion mode' : st.mode === 'commissioning' ? 'Calibration mode' : st.mode) : null}
        ${typeof b.pct === 'number' ? chip(`Battery ${b.pct}%`, b.red || b.low_volt ? 'bad' : b.warn ? 'warn' : '') : null}
        ${c != null ? chip(`Board ${c} °C`, heat) : null}
      </div>
      ${heat === 'bad' ? html`<p class="ours-bad ours-small">Hot. On 7 Dec your duck wobbled at 85-86 °C and then could not stand. Let it cool before walking.</p>`
        : heat === 'warn' ? html`<p class="ours-warn ours-small">Warm. Your duck wobbled at 85-86 °C on 7 Dec: keep walks short.</p>` : null}
      <dl class="ours-facts">
        <div><dt>Setup steps</dt><dd>${rows.length ? `${doneSteps} of ${rows.length} done` : '—'}</dd></div>
        <div><dt>Level check</dt><dd>${level}</dd></div>
      </dl>
      <div class="ours-home-acts">
        <a class="ours-btn primary" href="#/pad">Drive</a>
        <a class="ours-btn" href="#/imu">Level check</a>
        <a class="ours-btn" href="#/servos">Servos</a>
      </div>
    </div>
  </section>`;
}
