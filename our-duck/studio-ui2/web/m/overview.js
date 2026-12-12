// 总览：只看鸭子现在什么样（状态面板）。
// 动作都在「手柄」页，语音在「语音」页——总览不重复放按钮（2026-11-02 按用户要求去掉）。
// 3D 用的是桌面版同一套 Duck3D（web/duck3d.js），关节角来自 WS 的 state.joints[15]，
// pageScroll 打开：手机上单指留给页面滚动，两指才转视角（桌面总览也是这么配的）。
import { html, useState, useEffect, useRef } from '../vendor/preact-htm.module.js';
import { Duck3D } from '../duck3d.js';
import { postureCopy, readings } from './actions.js';
import { createSensorBandReader } from '../sensors.js';
import { api } from './link.js';

// ours ui2 2026-12-08 per Dhruv: his canvas's phone Overview: status + live duck, Drive, six health tiles, and the
// setup checklist's current step. Values come from the same state frame as before (readings / postureCopy).

function useSensors() {
  const [v, setV] = useState({ camera: null, tof: null });
  useEffect(() => {
    const reader = createSensorBandReader({ request: (kind) => api(`/api/${kind}`, undefined, 3500), onValue: setV });
    reader.start(); return () => reader.stop();
  }, []);
  return v;
}

function PhoneDuck({ st }) {
  const canvasRef = useRef(null);
  const duckRef = useRef(null);
  useEffect(() => {
    let d;
    try { d = new Duck3D(canvasRef.current, { view: 'front34', centerX: 0.5, centerY: 0.5, fill: 0.92, pageScroll: true, ground: 'none' }); }
    catch { return undefined; }
    duckRef.current = d;
    d.load('/model/').catch(() => {});
    return () => { try { d.dispose(); } catch { /* gone */ } };
  }, []);
  useEffect(() => { const d = duckRef.current; if (d && st) { d.setJoints(st.joints); d.setGravity(st.gravity); } }, [st]);
  return html`<div class="ui2-m-duck"><canvas ref=${canvasRef} aria-label="Live 3D view of the duck in its current pose" role="img"></canvas></div>`;
}

const SUB = { holding: 'Tap Drive, then Walk, and push the pad.', policy: 'Tap Drive and push the pad to walk.',
  walking: 'Walking. Let go of the pad and it stops.', limp: 'Servos are slack. Hold it, then tap Drive and Stand up.',
  sitting: 'Sitting. Tap Drive, then Stand up.' };

export function Overview({ st, live, age, name }) {
  const r = readings(st);
  const c = postureCopy(st, name);
  const sensors = useSensors();
  const old = !live || age > 1000;
  const rows = st?.onboarding?.rows || [];
  const doneN = rows.filter((x) => x.state === 'ok' || x.marked === 'done' || x.marked === 'skip').length;
  const nowRow = rows.find((x) => !(x.state === 'ok' || x.marked === 'done' || x.marked === 'skip'));
  const tile = (label, value, kind, href) => html`<a class="ui2-m-tile" href=${href}><span class="l">${label}</span>
    <span class="v"><span class=${'ui2-dot ' + (kind || '')} aria-hidden="true"></span>${value}</span></a>`;
  const cpu = typeof st?.cpu?.c === 'number' ? Math.round(st.cpu.c) : null;
  const sensorKind = (x) => (x?.state === 'online' || x?.state === 'ready' || x?.state === 'test' ? 'ok' : x?.state === 'error' ? 'warn' : '');
  // short tile words (his tiles are one line): the band's state, not its long sentence
  const SHORT = { off: 'Off', offline: 'Offline', online: 'Online', ready: 'OK', simulated: 'Simulated', test: 'Test image',
    waiting: 'Waiting', error: 'Error', checking: 'Checking', unknown: 'Not checked' };
  const word = (x) => (x ? SHORT[x.state] || x.word : '—');
  return html`<div class="ui2-m-page" data-ours-theme="keep">
    <section class="ui2-m-status" aria-label="Duck status">
      <div class="ui2-m-status-copy">
        <div class="ui2-pills"><span class=${'ui2-pill ' + (live ? 'ok' : 'warn')}>${live ? 'Connected' : 'Not live'}</span>
          <span class="ui2-pill">${st?.mode === 'commissioning' ? 'Calibration mode' : st?.mode === 'motion' ? 'Motion mode' : (st?.mode || '—')}</span></div>
        <h1>${c.h}</h1>
        <p>${SUB[st?.posture] || c.sub}</p>
        ${st?.start_error ? html`<p class="ui2-warn">${st.start_error}</p>` : null}
      </div>
      <${PhoneDuck} st=${st} />
    </section>
    <a class="ui2-m-drive" href="#/pad">Drive</a>
    <section class="ui2-m-health" aria-label="Health">
      ${tile('Battery', r.pct != null ? `${r.pct}%` : '—', r.pct == null ? '' : r.pct <= 15 ? 'bad' : r.pct <= 30 ? 'warn' : 'ok', '/#/settings/battery')}
      ${tile('Servos', r.online != null ? `${r.online} / ${r.total}` : '—', r.online != null && r.online === r.total ? 'ok' : 'warn', '/#/servos')}
      ${tile('IMU', r.imu || '—', r.imuKind === 'bad' ? 'bad' : r.imuKind === 'warn' ? 'warn' : r.imu ? 'ok' : '', '/#/imu')}
      ${tile('Board', cpu != null ? `${cpu} °C` : '—', cpu == null ? '' : cpu >= 84 ? 'bad' : cpu >= 80 ? 'warn' : 'ok', '/#/')}
      ${tile('Camera', word(sensors.camera), sensorKind(sensors.camera), '#/camera')}
      ${tile('ToF', word(sensors.tof), sensorKind(sensors.tof), '/#/tof')}
    </section>
    ${old ? html`<p class="ui2-small">${isFinite(age) ? `No update for ${Math.round(age / 1000)} s.` : 'No state yet.'} A standing duck stops by itself.</p>` : null}
    ${rows.length ? html`<section class="ui2-m-card" aria-label="Setup checklist">
      <div class="ui2-m-card-head"><h2>Setup checklist</h2><span class="ui2-small">${doneN} of ${rows.length} done</span></div>
      <div class="ui2-progress" aria-hidden="true"><div style=${{ width: `${Math.round((doneN / rows.length) * 100)}%` }}></div></div>
      ${nowRow ? html`<div class="ui2-m-step"><div><b>${nowRow.title || nowRow.label || nowRow.key}</b><span class="ui2-m-now">Do this now</span></div>
        <a class="ui2-btn" href="/#/">Do it</a></div>` : html`<p class="ui2-small">All setup steps are done.</p>`}
    </section>` : null}
    ${st?.todo?.length ? html`<section class="ui2-m-card"><div class="ui2-m-card-head"><h2>To check</h2></div>
      <ul class="ui2-m-todo">${st.todo.slice(0, 4).map((t) => html`<li>${typeof t === 'string' ? t : t.msg || t.text || t.why || ''}</li>`)}</ul></section>` : null}
  </div>`;
}
