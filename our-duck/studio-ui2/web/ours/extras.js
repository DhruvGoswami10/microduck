// Our Duck extras on top of Studio's pages (added 2026-12-08 per Dhruv). Plain English text: these are ours,
// not the designer's, so they are not in the translation dictionary.
//   OursLevelCard  - Level check on the IMU page: is the IMU tilted, or is it the legs?
// (8 Dec, ui2 per Dhruv: OursNavExtras, OursBanner and OursHome were replaced by ours/ui2/ (side menu, demo pill,
//  Overview, Open on phone) and removed; the English / 中文 switch moves to Settings.)
// Nothing here changes the duck. The Level card only measures (8 Dec: writing a corrected mount goes through
// Studio's step 3, which rewrites the whole calibration file and restarts robotd; we do that together, not from here).
import { html, useState, useEffect } from '../vendor/preact-htm.module.js';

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
  // ours ui2 2026-12-08 per Dhruv: laid out as his canvas's "Level check" card (three stand tiles, note, buttons);
  // the numbers table stays one click away.
  const counted = rows.filter((r) => r.counted !== false);
  const agree = sum?.agree_deg ?? 0.7;
  const [why, setWhy] = useState(false);
  const note = msg?.text || sum?.say || (counted.length >= 3 ? `3 of 3 stands.`
    : `${counted.length} of 3 stands. Lift the duck, put it down again, hands off, check again.`);
  const noteKind = msg ? (msg.bad ? 'bad' : 'ok') : sum?.say ? (sum.agreed ? (sum.verdict === 'ok' ? 'ok' : 'warn') : '') : '';
  return html`<section class="ui2-card ours-level" aria-label="Level check">
    <div class="ui2-card-head"><h2 class="ui2-h2" id="ours-level-h">Level check</h2><span class="ui2-pill">${counted.length} of 3 stands</span></div>
    <p class="ui2-p">Is the IMU tilted, or is it the legs? This takes the legs out first, so only a real IMU error gets fixed.</p>
    <ol class="ui2-imu-steps">
      <li>Duck on a flat, hard floor, standing (HOME, or walking with no command). Hands off.</li>
      <li>Press Check this stand and wait 6 s.</li>
      <li>Lift the duck, put it down again, check again. Three stands must agree within ${agree}°.</li>
    </ol>
    <div class="ui2-level-tiles">
      ${[0, 1, 2].map((i) => { const r = counted[i];
        return html`<div class=${'ui2-level-tile' + (r ? ' on' : '')}><span class="ui2-small">Stand ${i + 1}</span>
          <span class="ui2-level-val"><span class=${'ui2-dot' + (r ? ' ok' : '')} aria-hidden="true"></span>${r ? 'Checked' : 'Not yet'}</span>
          ${r ? html`<span class="ui2-small" title="IMU error: nose-down / right-down, degrees">${fmt(r.bias?.[0])} / ${fmt(r.bias?.[1])}</span>` : null}</div>`; })}
    </div>
    <p class=${'ui2-level-note ' + noteKind} aria-live="polite">${note}</p>
    ${sum?.agreed && sum.verdict === 'fix' && sum.new_mount_wxyz ? html`<p class="ui2-small">Corrected mount for robotd:
      [${(sum.current_mount_wxyz || []).map((v) => v.toFixed(4)).join(', ')}] → [${sum.new_mount_wxyz.map((v) => v.toFixed(4)).join(', ')}].
      Nothing is written from this page: we write it together, with the duck held, and robotd checks it itself.</p>` : null}
    <div class="ui2-acts ui2-level-acts">
      <button type="button" class=${'ui2-btn' + (busy || counted.length >= 3 ? '' : ' primary')} disabled=${busy} onClick=${measure}>${busy ? 'Measuring… keep still' : 'Check this stand'}</button>
      <button type="button" class="ui2-btn" disabled=${busy || !rows.length} onClick=${clear}>Clear</button>
      <a href="#/imu" class="ui2-level-why" onClick=${(e) => { e.preventDefault(); setWhy((v) => !v); }} aria-expanded=${why ? 'true' : 'false'}>Why not just Studio's standing calibration?</a>
    </div>
    ${why ? html`<p class="ui2-small">Studio's standing calibration assumes the body is level at HOME. Any tilt it sees while standing, including tilt that comes from the legs (joint zeros), goes into the IMU direction. Over 5° it asks you to confirm. This check works out the body tilt the legs cause first (the designer's own method, with your duck's real joint angles), so only the IMU's own error is corrected.</p>` : null}
    ${rows.length ? html`<details class="ui2-small"><summary>Show the numbers (${rows.length} ${rows.length === 1 ? 'stand' : 'stands'})</summary>
      <table class="ui2-level-table"><thead><tr><th>Stand</th><th>IMU reads</th><th>Legs explain</th><th>IMU error</th><th></th></tr></thead>
      <tbody>${rows.map((r, i) => html`<tr class=${r.counted === false ? 'dim' : ''}><td>${i + 1}</td>
        <td>${fmt(r.measured?.[0])} / ${fmt(r.measured?.[1])}</td>
        <td>${fmt(r.expected?.[0])} / ${fmt(r.expected?.[1])}</td>
        <td><b>${fmt(r.bias?.[0])} / ${fmt(r.bias?.[1])}</b></td>
        <td>${r.counted === false ? 'not counted: no lift before it' : 'counted'}</td></tr>`)}</tbody></table>
      <p>Numbers are nose-down / right-down, in degrees.</p></details>` : null}
  </section>`;
}

