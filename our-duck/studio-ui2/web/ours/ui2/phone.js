// Our Duck Studio ui2: "Open on phone" (added 2026-12-08 per Dhruv: his canvas, artboard "Open on phone").
// The three addresses come from Studio's own network state (studio/net.py addresses(): ip / host / local), so the
// page always shows the duck's real ones. Each code opens the phone controller (/m) at that address.
// Replaces our earlier QR pop-up in the side menu (OursNavExtras, removed the same day).
import { html, useState } from '../../vendor/preact-htm.module.js';
import { copyText } from './shell.js';

// exported 2026-12-09 per Dhruv's review: Settings' address list uses the same three labels (one owner)
export const CARDS = [
  ['local', 'iPhone and Mac', 'Use this one on an iPhone, iPad or Mac.'],
  ['ip', 'Any device, by IP', 'Works on any device. It changes with a new router or a new address.'],
  ['host', 'Windows PC', 'Works even with a proxy on.'],
];

function QrCard({ title, url, sub }) {
  const [said, setSaid] = useState('');
  const copy = async () => { setSaid((await copyText(url)) ? 'Copied' : 'Select the address and copy it'); setTimeout(() => setSaid(''), 2500); };
  return html`<section class="ui2-card ui2-qr-card" aria-label=${title}>
    <h2 class="ui2-h2">${title}</h2>
    ${url ? html`<img class="ui2-qr" alt=${`QR code for ${url}`} src=${`/api/ours/qr.svg?text=${encodeURIComponent(url)}`} width="200" height="200" />
      <span class="ui2-qr-url">${url}</span>` : html`<div class="ui2-qr ui2-qr-none">Not known yet</div>`}
    <span class="ui2-small">${sub}</span>
    <button type="button" class="ui2-btn" disabled=${!url} onClick=${copy} aria-live="polite">${said || 'Copy address'}</button>
  </section>`;
}

export function Ui2OpenOnPhone({ st }) {
  const net = st?.net || {};
  const byKind = Object.fromEntries((net.urls || []).map((u) => [u.kind, u.url]));
  const phoneUrl = (base) => (base ? base.replace(/\/?$/, '/') + 'm' : '');
  const wifi = !net.known ? null : net.mode === 'hotspot' ? `Hotspot: ${net.hotspot?.ssid || 'on'}` : net.ssid ? `WiFi: ${net.ssid}` : 'WiFi';
  return html`<div class="ui2-page" data-ours-theme="keep">
    <div class="ui2-page-head">
      <div><h1 class="ui2-h1">Open on phone</h1>
        <p>Put the phone on the same WiFi as the duck, then scan the code for your device with its camera.</p></div>
      ${wifi ? html`<span class=${'ui2-pill' + (net.mode === 'wifi' && net.ssid ? ' ok' : net.mode === 'hotspot' ? ' warn' : '')}>${wifi}</span>` : null}
    </div>
    <div class="ui2-qr-row">${CARDS.map(([kind, title, sub]) => html`<${QrCard} key=${kind} title=${title} sub=${sub} url=${phoneUrl(byKind[kind])} />`)}</div>
    <div class="ui2-cols">
      <section class="ui2-card ui2-col-main" aria-label="If it doesn't open">
        <h2 class="ui2-h2">If it doesn't open</h2>
        <ul class="ui2-list">
          <li>If an Android phone can't open a named address, use the IP code.</li>
          <li>The IP changes with a new router or a new address, so scan again after that.</li>
          <li>If a computer running Clash in TUN mode still can't open it, set the LAN (192.168.0.0/16) to direct in Clash.</li>
        </ul>
      </section>
      <section class="ui2-card ui2-col-side" aria-label="On the phone">
        <h2 class="ui2-h2">On the phone</h2>
        <p class="ui2-p">The phone opens the touch controller: pads for your thumbs and one button per action. The phone mic needs the HTTPS certificate from Settings.</p>
        <div class="ui2-acts"><a class="ui2-btn primary" href="/m" target="_blank" rel="noopener">Preview the phone controller</a>
          <a class="ui2-btn" href="#/settings">HTTPS certificate</a></div>
      </section>
    </div>
  </div>`;
}
