// Our Duck Studio ui2: the frame around every page (added 2026-12-08 per Dhruv: his "Pad redesign" canvas).
//   Ui2Nav       - the side menu: brand, the pages with their icons, then Open on phone / Light-Dark mode / Settings
//   OursDemoPill - "Demo · nothing here moves your real duck" in the top bar, only in the computer demo
// Which page is current comes from app.js (navCur), the one owner of that rule. The top bar itself stays the
// designer's TopBar (Go limp + Space, Auto, Safe shutdown keep his logic); ui2/shell.css gives it the new look.
import { html, useState, useEffect } from '../../vendor/preact-htm.module.js';
import { THEME, setTheme } from '../theme.js';

// stroke icons, copied from the canvas (24 x 24, stroke 1.8, round caps and joins)
const P = {
  home: html`<path d="M3 10.5 12 3l9 7.5V20a1 1 0 0 1-1 1h-5v-6H9v6H4a1 1 0 0 1-1-1z"></path>`,
  pad: html`<rect x="2" y="6" width="20" height="12" rx="6"></rect><path d="M6 12h4M8 10v4M15 13h.01M18 11h.01"></path>`,
  mic: html`<rect x="9" y="2" width="6" height="12" rx="3"></rect><path d="M5 11a7 7 0 0 0 14 0M12 18v4"></path>`,
  camera: html`<path d="M3 8a2 2 0 0 1 2-2h2.5l1.5-2h6l1.5 2H19a2 2 0 0 1 2 2v10a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z"></path><circle cx="12" cy="13" r="3.5"></circle>`,
  tof: html`<circle cx="6" cy="12" r="2"></circle><path d="M11 8a6 6 0 0 1 0 8M15 5a10 10 0 0 1 0 14"></path>`,
  servo: html`<rect x="3" y="7" width="14" height="10" rx="2"></rect><circle cx="10" cy="12" r="2.5"></circle><path d="M17 10h4v4h-4"></path>`,
  imu: html`<path d="M12 3v18M3 12h18"></path><circle cx="12" cy="12" r="4"></circle>`,
  motion: html`<circle cx="12" cy="12" r="9"></circle><path d="m10 8.5 5 3.5-5 3.5z"></path>`,
  logs: html`<path d="M8 6h12M8 12h12M8 18h12M4 6h.01M4 12h.01M4 18h.01"></path>`,
  phone: html`<rect x="7" y="2" width="10" height="20" rx="2"></rect><path d="M11 18h2"></path>`,
  sun: html`<circle cx="12" cy="12" r="4"></circle><path d="M12 2v2M12 20v2M2 12h2M20 12h2M5 5l1.5 1.5M17.5 17.5 19 19M5 19l1.5-1.5M17.5 6.5 19 5"></path>`,
  settings: html`<path d="M4 7h10M18 7h2M4 17h4M12 17h8"></path><circle cx="16" cy="7" r="2"></circle><circle cx="10" cy="17" r="2"></circle>`,
};
// Copy text: the clipboard API needs https; the duck's page is often plain http, so fall back to a hidden textarea.
// One helper for every ui2 copy button (Open on phone, Logs).
export async function copyText(text) {
  try { await navigator.clipboard.writeText(text); return true; } catch { /* http page: no clipboard API */ }
  try {
    const t = document.createElement('textarea'); t.value = text; t.setAttribute('readonly', ''); t.style.position = 'fixed'; t.style.opacity = '0';
    document.body.appendChild(t); t.select(); const ok = document.execCommand('copy'); t.remove(); return ok;
  } catch { return false; }
}

export const icon = (name, cls = 'ui2-i') => html`<svg class=${cls} viewBox="0 0 24 24" aria-hidden="true">${P[name]}</svg>`;

// route, icon, label: the canvas's order
const PAGES = [
  ['/', 'home', 'Overview'], ['/pad', 'pad', 'Controller'], ['/microphone', 'mic', 'Microphone'],
  ['/camera', 'camera', 'Camera'], ['/tof', 'tof', 'ToF'], ['/servos', 'servo', 'Servos'], ['/imu', 'imu', 'IMU'],
  ['/actions', 'motion', 'Motion'], ['/logs', 'logs', 'Logs'],
];

export function Ui2Nav({ cur, onSame }) {
  const a = (route, ico, label) => {
    const href = '#' + route;
    return html`<a class="ui2-nav-item" href=${href} aria-current=${cur(route)} onClick=${(e) => onSame(e, href)}>${icon(ico)}<span>${label}</span></a>`;
  };
  const toLight = THEME !== 'light';
  return html`<nav class="ui2-nav" aria-label="Main" data-ours-theme="keep">
    <div class="ui2-brand"><img src="/ours/photos/duck-avatar.jpg" alt="" width="32" height="32" /><span>Our Duck</span></div>
    <div class="ui2-nav-list">${PAGES.map(([r, i, l]) => a(r, i, l))}</div>
    <div class="ui2-nav-foot">
      ${a('/phone', 'phone', 'Open on phone')}
      <button type="button" class="ui2-nav-item" onClick=${() => setTheme(toLight ? 'light' : 'dark')}>${icon('sun')}<span>${toLight ? 'Light mode' : 'Dark mode'}</span></button>
      ${a('/settings', 'settings', 'Settings')}
    </div>
  </nav>`;
}

// Only the computer demo (run with --ours-demo) says so; on the duck /api/ours/info has no demo text and this is empty.
let infoP = null;
function info() {
  if (!infoP) infoP = fetch('/api/ours/info', { cache: 'no-store' }).then((r) => r.json()).catch(() => { infoP = null; return {}; });
  return infoP;
}
export function OursDemoPill() {
  const [demo, setDemo] = useState('');
  useEffect(() => { info().then((j) => setDemo(j?.demo || '')); }, []);
  if (!demo) return null;
  return html`<span class="ui2-pill warn" title=${demo}>Demo · nothing here moves your real duck</span>`;
}
