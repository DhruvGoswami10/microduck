// Our Duck Studio ui2: the Overview page (added 2026-12-08 per Dhruv: his canvas, artboard "Overview").
// Layout is his; the data and every action stay the designer's:
//   hero text      <- stageCopy() (the designer's headline/sub/next action for this state) + driverLine()
//   setup checklist <- the designer's Onboard (real 6 steps, two-tap confirms, step 3 "write to robotd")
//   health          <- the designer's Band (battery, servos, IMU, camera/ToF, board), restyled as tiles
//   3D duck         <- duck3d.js, no floor here (the floor is the Servos page's)
// app.js passes those parts in, so each rule keeps one owner.
import { html, useState, useEffect, useRef } from '../../vendor/preact-htm.module.js';
import { Duck3D } from '../../duck3d.js';
import { icon } from './shell.js';

function HeroDuck({ st }) {
  const canvasRef = useRef(null);
  const duckRef = useRef(null);
  const [ready, setReady] = useState(false);
  useEffect(() => {
    // ground 'none': his Overview draws only a soft drop-shadow under the duck (CSS, --ui2-shadow-3d), no floor
    const d = new Duck3D(canvasRef.current, { view: 'front34', centerX: 0.5, centerY: 0.5, fill: 0.9, pageScroll: true, ground: 'none' });
    duckRef.current = d;
    d.load('model/').then(() => setReady(true)).catch(() => {});
    return () => d.dispose();
  }, []);
  useEffect(() => {
    if (!duckRef.current || !st) return;
    duckRef.current.setJoints(st.joints);
    duckRef.current.setGravity(st.gravity);
  }, [st]);
  const old = st?.joints_age_ms == null || st.joints_age_ms > 1000;
  return html`<div class="ui2-hero-duck">
    <canvas ref=${canvasRef} class=${old ? 'stale' : ''} aria-label="Live 3D view of the duck in its current pose" role="img"></canvas>
    ${!ready ? html`<span class="ui2-small ui2-hero-loading">Loading the 3D duck…</span>` : null}
  </div>`;
}

let levelP = null;
function levelInfo() {
  if (!levelP) levelP = fetch('/api/ours/level', { cache: 'no-store' }).then((r) => r.json()).catch(() => ({}));
  setTimeout(() => { levelP = null; }, 5000);
  return levelP;
}

export function Ui2Overview({ st, live, open, name, copy, inControl, Onboard, Band, bandOn, bandProps }) {
  const [level, setLevel] = useState(null);
  useEffect(() => { levelInfo().then(setLevel); }, [st?.posture]);
  const ob = st?.onboarding;
  const rows = ob?.rows || [];
  const doneN = rows.filter((r) => r.state === 'ok' || r.marked === 'done' || r.marked === 'skip').length;
  const pct = rows.length ? Math.round((doneN / rows.length) * 100) : 0;
  const counted = level?.counted ?? level?.stands_counted ?? (Array.isArray(level?.stands) ? level.stands.filter((s) => s.counted).length : null);
  const connected = open && live;
  // our heat note (moved from the old home card, 8 Dec): the designer warns from 80 °C; his duck wobbled at 85-86 °C on 7 Dec
  const board = typeof st?.cpu?.c === 'number' ? Math.round(st.cpu.c) : null;
  const heat = board == null ? null : board >= 84 ? 'bad' : board >= 80 ? 'warn' : null;
  // The designer's subtitle says "scroll down to Remote" for these states; in this layout the Remote is the
  // Controller page, so the Overview says that instead (his canvas's wording for "holding").
  const SUB = {
    holding: html`Open the controller, press Start walking, then move with <kbd>W</kbd> <kbd>A</kbd> <kbd>S</kbd> <kbd>D</kbd>. On a phone you get the touch controller.`,
    limp: 'Hold it up with both hands, then open the controller and press Stand up (or press + on the gamepad).',
    policy: html`Ready to walk: move with <kbd>W</kbd> <kbd>A</kbd> <kbd>S</kbd> <kbd>D</kbd> on the controller or push the gamepad stick. Stop (stand still) or + on the gamepad stops it.`,
    sitting: 'Sitting. Press Stand up on the controller, or press down on the gamepad D-pad.',
  };
  const sub = live && st?.posture in SUB ? SUB[st.posture] : copy?.sub || '';
  const modeWord = !st ? 'Connecting' : st.mode === 'commissioning' ? 'Calibration mode' : st.mode === 'motion' ? 'Motion mode' : (st.mode || 'Mode unknown');
  return html`<div class="ui2-overview" data-ours-theme="keep">
    <section class="ui2-hero" aria-label="Duck status">
      <div class="ui2-hero-copy">
        <div class="ui2-pills">
          <span class=${'ui2-pill ' + (connected ? 'ok' : 'warn')}>${connected ? 'Connected' : open ? 'Not live' : 'Not connected'}</span>
          <span class="ui2-pill">${modeWord}</span>
          ${inControl ? html`<span class="ui2-pill">${inControl}</span>` : null}
        </div>
        <h1 class="ui2-hero-h1">${copy?.h || name}</h1>
        <p class="ui2-hero-p">${sub}</p>
        <div class="ui2-hero-acts">
          <a class="ui2-btn primary ui2-btn-wide" href="#/pad">Drive</a>
          <a class="ui2-btn" href="#/imu">Level check ${counted != null ? html`<span class="ui2-small">${counted} of 3 stands</span>` : null}</a>
          <a class="ui2-btn" href="#/servos">Servos</a>
          <a class="ui2-btn" href="#/phone">${icon('phone')}Open on phone</a>
        </div>
        ${copy?.tip ? html`<p class="ui2-small">${copy.tip}</p>` : null}
        ${heat ? html`<p class=${'ui2-heat ' + heat} role="status">${heat === 'bad'
          ? `Hot (${board} °C). On 7 Dec your duck wobbled at 85–86 °C and then could not stand. Let it cool before walking.`
          : `Warm (${board} °C). Your duck wobbled at 85–86 °C on 7 Dec, so keep walks short.`}</p>` : null}
      </div>
      <${HeroDuck} st=${st} />
    </section>

    <div class="ui2-cols">
      <section class="ui2-card ui2-checklist" aria-label="Setup checklist" style="flex: 3 1 560px">
        <div class="ui2-card-head">
          <h2 class="ui2-h2">Setup checklist</h2>
          ${rows.length ? html`<span class="ui2-pill">${doneN} of ${rows.length} done</span>` : null}
        </div>
        ${rows.length ? html`<div class="ui2-progress" aria-hidden="true"><div style=${{ width: pct + '%' }}></div></div>` : null}
        <${Onboard} st=${st} live=${live} />
      </section>
      <div class="ui2-col-side">
        <section class="ui2-card ui2-health" aria-label="Health">
          <div class="ui2-card-head"><h2 class="ui2-h2">Health</h2>
            <span class="ui2-small">${connected ? 'Live' : 'Not live'}</span></div>
          ${bandOn ? html`<${Band} ...${bandProps} />` : null}
        </section>
        <section class="ui2-card" aria-label="Debug with AI" data-ai-ssh>
          <h2 class="ui2-h2">Need AI to help you debug?</h2>
          <p class="ui2-p">No monitor needed. Set up SSH from this page, and an AI coding assistant on your computer can connect to the board.</p>
          <a class="ui2-btn" href="#/settings/ssh" style="align-self: flex-start">Let AI connect to the duck (SSH)</a>
        </section>
      </div>
    </div>
  </div>`;
}
