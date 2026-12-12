// 总览仪表带的「电池」格（battery-plan.md v2 §5）：数从后端的估算器来（studio/battery.py，st.battery），这里只画。
// 点开看「这个数怎么来的」（估算器给的 detail 一行一行列出来）。过红线、电压很低各响一声短音（只在浏览器里，
// 跟 IMU 页共用静音开关 studio.imu.mute）。只警告：页面上不放任何会让鸭子动的东西。
import { html, useState, useEffect, useLayoutEffect, useRef } from './vendor/preact-htm.module.js';

const MUTE_KEY = 'studio.imu.mute';          // 跟 IMU 页同一个（web/imu.js）
export function loadMute() { try { return localStorage.getItem(MUTE_KEY) === '1'; } catch { return false; } }
export function saveMute(v) { try { localStorage.setItem(MUTE_KEY, v ? '1' : '0'); } catch { /* 隐私模式 */ } }

// 浏览器要求「用户点过」才能出声：页面上第一次点击时把声音准备好
let actx = null;
function unlock() {
  try {
    const C = window.AudioContext || window.webkitAudioContext;
    if (!C) return;
    actx = actx || new C();
    if (actx.state === 'suspended') actx.resume();
  } catch { actx = null; }
}
document.addEventListener('pointerdown', unlock, { capture: true, passive: true });
document.addEventListener('keydown', unlock, { capture: true });

function beep() {
  if (!actx || loadMute()) return;
  try {
    const t = actx.currentTime + 0.01;
    for (const [f, dt] of [[660, 0], [440, 0.16]]) {          // 往下走的两声：跟 IMU 页「做够了」往上走的区分开
      const o = actx.createOscillator(), g = actx.createGain();
      o.frequency.value = f;
      g.gain.setValueAtTime(0.0001, t + dt);
      g.gain.exponentialRampToValueAtTime(0.12, t + dt + 0.02);
      g.gain.exponentialRampToValueAtTime(0.0001, t + dt + 0.14);
      o.connect(g).connect(actx.destination);
      o.start(t + dt);
      o.stop(t + dt + 0.16);
    }
  } catch { /* 出不了声就算了 */ }
}

// 样式只在这个文件里（不动 styles.css）
const CSS = `
.bat-cell { position: relative; }
.bat-hit { all: unset; box-sizing: border-box; display: flex; flex-direction: column; gap: 2px; cursor: pointer; border-radius: 8px; }
.bat-hit:focus-visible { outline: 2px solid var(--blue); outline-offset: 4px; }
.bat-cell .bat-row { display: flex; align-items: baseline; gap: 4px; }
.bat-cell .bat-bar { position: relative; width: 120px; height: 4px; margin-left: 14px; border-radius: 2px; background: #E5E5EA; align-self: center; }
.bat-cell .bat-bar > i { position: absolute; left: 0; top: 0; height: 4px; border-radius: 2px; }
.bat-cell .bat-bar > b { position: absolute; top: -3px; width: 1px; height: 10px; background: #8E8E93; }
.bat-cell .small { display: flex; align-items: center; gap: 6px; }
.bat-cell.warn .big, .bat-cell.warn .small { color: var(--warn); }
.bat-cell.bad .big, .bat-cell.bad .small { color: var(--danger); }
.bat-pop { position: absolute; z-index: 30; left: 12px; top: calc(100% - 6px); width: min(440px, calc(100vw - 40px));
  padding: 12px 16px 14px; font-size: 13px; line-height: 1.65; color: var(--text); box-shadow: 0 8px 28px rgba(0,0,0,.14), inset 0 0 0 1px var(--board-edge); }
.bat-pop h3 { margin: 0 0 6px; font-size: 14px; font-weight: 600; }
.bat-pop ul { margin: 0; padding-left: 18px; }
.bat-pop li + li { margin-top: 2px; }
.bat-pop .bat-foot { margin-top: 8px; display: flex; justify-content: space-between; gap: 12px; }
@media (max-width: 720px) { .bat-pop { left: 0; } }
`;
if (!document.getElementById('bat-css')) {
  const s = document.createElement('style');
  s.id = 'bat-css';
  s.textContent = CSS;
  document.head.appendChild(s);
}

const f2 = (v) => (typeof v === 'number' && isFinite(v) ? v.toFixed(2) : '—');

/** 小字一行：电压 · 怎么估的 */
function smallLine(b) {
  if (!b || !b.mode) return '—';
  if (b.mode === 'no_data') return typeof b.rd_volts === 'number' ? `${f2(b.rd_volts)} V · 主程序读数` : '读不到电压';
  if (b.mode === 'estimating') {
    const v = typeof b.volts === 'number' ? `${f2(b.volts)} V · ` : (typeof b.rd_volts === 'number' ? `${f2(b.rd_volts)} V · ` : '');
    return `${v}估算中${typeof b.estimating_left_s === 'number' ? `，${b.estimating_left_s} 秒` : ''}`;
  }
  if (b.mode === 'bench') return b.why || '台架电源';         // 大字已经是电压了
  return `${f2(b.volts)} V · ${b.why || ''}`;
}

/** 过红线 / 电压很低：从「没亮」到「亮」的那一下响一声（刚打开页面就已经亮着的不响） */
function useBeep(b) {
  const prev = useRef(null);
  const on = { red: !!b?.red, low: !!b?.low_volt };
  useEffect(() => {
    const p = prev.current;
    if (p && ((on.red && !p.red) || (on.low && !p.low))) beep();
    prev.current = on;
  }, [on.red, on.low]);
}

// ours ui2 2026-12-08 per Dhruv: the alert sound has one owner, BatteryBeep, mounted once in app.js Main for every
// page. A BatteryCell only shows the battery, so it can appear on more than one page without beeping twice.
export function BatteryBeep({ b }) { useBeep(b || {}); return null; }

export function BatteryCell({ b }) {
  b = b || {};
  const [open, setOpen] = useState(false);
  const ref = useRef(null);
  // 点开就挂上 Esc / 点别处收起：用 useLayoutEffect（跟弹窗同一拍挂上）。useEffect 要等下一帧（最多 100 ms），
  // 刚点开马上按 Esc 会没反应（电池 e2e 全套跑时偶发卡在「按 Esc 收起」就是这个）
  useLayoutEffect(() => {
    if (!open) return undefined;
    const away = (e) => { if (ref.current && !ref.current.contains(e.target)) setOpen(false); };
    const esc = (e) => { if (e.key === 'Escape' || e.keyCode === 27) setOpen(false); };
    document.addEventListener('pointerdown', away);
    document.addEventListener('keydown', esc);
    return () => { document.removeEventListener('pointerdown', away); document.removeEventListener('keydown', esc); };
  }, [open]);

  const bench = b.mode === 'bench';
  const pct = typeof b.pct === 'number' ? Math.round(b.pct)
    : (typeof b.rd_pct === 'number' && (b.mode === 'no_data' || b.mode === 'estimating') ? Math.round(b.rd_pct) : null);
  const kind = b.level === 'error' ? 'bad' : b.level === 'warn' ? 'warn' : '';
  // ours ui2 2026-12-09 per Dhruv's review: his health tile (label, dot + value, one short line under it). The bar and the
  // long note are gone from the tile; the "how is this worked out" popover keeps every detail one click away.
  const dot = bench || pct !== null ? (kind || 'ok') : '';
  const value = bench ? `${f2(b.volts)} V` : `${pct ?? '—'}%`;
  const sub = !bench && typeof b.volts === 'number' ? `${f2(b.volts)} V` : smallLine(b);
  const title = bench ? '电源电压' : '电量怎么算的';
  return html`<div class=${'bat-cell' + (kind ? ` ${kind}` : '')} ref=${ref} data-mode=${b.mode || ''}>
    <button class="bat-hit" type="button" aria-expanded=${open ? 'true' : 'false'} aria-label=${`电池：${bench ? `${f2(b.volts)} V` : pct ?? '—'}${bench ? '' : '%'}，点开看怎么算的`}
      onClick=${() => setOpen((o) => !o)}>
      <span class="label"><i class=${'ui2-dot ' + dot} aria-hidden="true"></i>电池</span>
      <span class="v num"><i class=${'ui2-dot ' + dot} aria-hidden="true"></i>${value}</span>
      <span class="small num">${sub}</span>
    </button>
    ${open ? html`<div class="bat-pop board" role="dialog" aria-label=${title}>
      <h3>${title}</h3>
      <ul>${(b.detail || ['还没有读数']).map((line) => html`<li>${line}</li>`)}</ul>
      <div class="bat-foot"><a href="#/settings" onClick=${() => setOpen(false)}>电池设置 ›</a>
        <a href="#/logs" onClick=${() => setOpen(false)}>看日志</a></div>
    </div>` : null}
  </div>`;
}
