// Our Duck Studio ui2: the ToF and Camera pages (added 2026-12-08 per Dhruv: his canvas, artboards "ToF distance"
// and "Camera"). The old pages' class hooks (tof-grid, data-zone/data-kind, tof-status, camera-status, camera-start ...)
// are kept on purpose: tests/sensors_e2e.mjs checks the real behaviour through them. Layout is his; every reading and action is the designer's (sensors.js): createTofReader, the
// camera session (WebRTC via camera-link.js), usePower (with his "turn it off?" confirm), the state words.
import { html, useState, useEffect, useRef } from '../../vendor/preact-htm.module.js';
import { createTofReader, emptyTof, useVisible, usePower, useCameraSession, CameraScreen, cameraSource, TOF_STATES } from '../../sensors.js';
import { icon } from './shell.js';

const warnIcon = html`<svg class="ui2-i" viewBox="0 0 24 24" aria-hidden="true"><path d="M12 4 2.5 20h19z"></path><path d="M12 10v5M12 17.5h.01"></path></svg>`;

function Switch({ on, label, onClick, disabled, title }) {
  return html`<button type="button" class="ui2-switch" role="switch" aria-checked=${on ? 'true' : 'false'} disabled=${disabled} onClick=${onClick} title=${title}>
    <span class="track" aria-hidden="true"></span>${label} ${on ? 'on' : 'off'}</button>`;
}

function Banner({ title, sub, action }) {
  return html`<section class="ui2-banner" aria-label="Problem" role="status">${warnIcon}<div><b>${title}</b>${sub ? html`<span>${sub}</span>` : null}</div>${action}</section>`;
}

// ================================================================ ToF
export function Ui2TofPage({ api }) {
  const [value, setValue] = useState(emptyTof('loading', '正在读取 ToF…'));
  const [attempt, setAttempt] = useState(0), [sel, setSel] = useState(null);
  const visible = useVisible();
  useEffect(() => {
    if (!visible) { setValue(emptyTof('hidden', '返回这一页后自动重新读取。')); return; }
    const reader = createTofReader({ request: (signal) => api('/api/tof', undefined, 3500, signal), onValue: setValue });
    reader.start(); return () => reader.stop();
  }, [api, visible, attempt]);
  const reload = () => setAttempt((n) => n + 1);
  const off = value.state === 'off' || value.state === 'absent';
  const power = usePower({ api, kind: 'tof', off, onDone: reload });
  const ready = value.state === 'ready';
  const zones = ready ? value.zones : Array(64).fill(null);
  const near = value.nearest_mm, far = value.farthest_mm, span = Math.max(1, (far || 0) - (near || 0));
  const word = off ? (value.state === 'absent' ? 'not found' : 'off') : ready ? 'reading' : value.state === 'hidden' ? 'paused' : 'unavailable';
  const chip = ready ? 'ok' : off ? '' : 'warn';
  const picked = ready && sel != null ? value.zones[sel] : null;
  const where = (i) => `Row ${Math.floor(i / 8) + 1}, column ${i % 8 + 1}`;
  return html`<div class="ui2-page tof-page" data-ours-theme="keep">
    <div class="ui2-page-head">
      <div><h1 class="ui2-h1">ToF distance</h1>
        <p>8 × 8 zone distances in mm. Shown in the sensor's raw rows and columns, not aligned with the camera image.</p></div>
      <span class=${'ui2-pill tof-status ' + chip} data-state=${value.state} aria-live="polite">Sensor: ${word}</span>
    </div>
    ${!ready && !off && value.state !== 'hidden' ? html`<${Banner} title=${value.reason || TOF_STATES[value.state] || 'No readings'}
      sub=${value.sensor ? `Sensor: ${value.sensor}. Zones fill in as soon as readings arrive.` : 'Sensor model unconfirmed. Zones fill in as soon as readings arrive.'}
      action=${html`<button type="button" class="ui2-btn" onClick=${reload}>Reload</button>`} />` : null}
    ${off ? html`<${Banner} title=${value.reason || TOF_STATES[value.state]} sub=${power.error || ''}
      action=${html`<button type="button" class="ui2-btn primary" disabled=${power.busy} onClick=${power.flip}>${power.busy ? 'Please wait…' : 'Turn on ToF'}</button>`} />` : null}
    <div class="ui2-cols">
      <section class="ui2-card ui2-col-main" aria-label="Zone distances">
        <div class="ui2-card-head"><h2 class="ui2-h2">Zones</h2>
          ${value.simulated ? html`<span class="ui2-pill warn">Sample data</span>` : null}
          <${Switch} on=${!off} label="ToF" disabled=${power.busy} onClick=${power.flip} /></div>
        ${power.error ? html`<p class="ui2-small" role="alert">${power.error}</p>` : null}
        <div class="ui2-tof-grid tof-grid" role="group" aria-label="8 by 8 zone distances" aria-busy=${!ready}>
          ${zones.map((z, i) => {
            if (!z) return html`<button type="button" key=${i} class="ui2-zone empty" data-zone=${i} data-kind="empty" disabled aria-label=${`${where(i)}: no reading`}>·</button>`;
            if (z.kind === 'range') {
              const k = Math.round(((z.mm - near) / span) * 6);
              return html`<button type="button" key=${i} class=${`ui2-zone r${k}` + (sel === i ? ' sel' : '')} data-zone=${i} data-kind="range" onClick=${() => setSel(i)}
                title=${`${where(i)}: ${z.mm} mm`} aria-label=${`${where(i)}: ${z.mm} mm`}>${z.mm}</button>`;
            }
            const t = z.kind === 'no_target' ? '—' : '×';
            return html`<button type="button" key=${i} class=${'ui2-zone other' + (sel === i ? ' sel' : '')} data-zone=${i} data-kind=${z.kind} onClick=${() => setSel(i)}
              aria-label=${`${where(i)}: ${z.kind === 'no_target' ? 'no target' : 'invalid'}`}>${t}</button>`;
          })}
        </div>
        <div class="ui2-tof-legend">
          <span class="ui2-ramp-row"><span>Near ${ready && near != null ? near + ' mm' : ''}</span><span class="ui2-ramp" aria-hidden="true">${[0, 1, 2, 3, 4, 5, 6].map((k) => html`<i class=${'r' + k}></i>`)}</span><span>Far ${ready && far != null ? far + ' mm' : ''}</span></span>
          <span>— No target</span><span>× Invalid</span>
        </div>
        <p class="ui2-small">Click any zone to see its mm value and status. Row 1 is the top row and column 1 is on the left, as the sensor reports them.</p>
      </section>
      <div class="ui2-col-side">
        <section class="ui2-card" aria-label="Selected zone">
          <h2 class="ui2-h2">Selected zone</h2>
          <div aria-live="polite" class="ui2-big-read">
            <span class="ui2-small">${picked ? where(sel) : 'No zone selected'}</span>
            <span class="ui2-big">${!picked ? '—' : picked.kind === 'range' ? `${picked.mm} mm` : picked.kind === 'no_target' ? 'No target' : 'Invalid'}</span>
            <span class="ui2-muted ui2-13">${!picked ? 'Click a zone in the grid.' : picked.kind === 'range' ? 'Status: valid distance'
              : picked.kind === 'no_target' ? 'Status: nothing in range for this zone' : 'Status: the sensor flagged this reading as invalid'}</span>
          </div>
        </section>
        <section class="ui2-card" aria-label="Sensor summary">
          <h2 class="ui2-h2">Summary</h2>
          <div class="ui2-rows">
            <div class="ui2-row"><span>Valid zones</span><span class="tof-valid">${ready ? `${value.valid_count} / 64` : '—'}</span></div>
            <div class="ui2-row"><span>Nearest valid distance</span><span class="tof-nearest">${ready && near != null ? `${near} mm` : '—'}</span></div>
            <div class="ui2-row"><span>Farthest valid distance</span><span class="tof-farthest">${ready && far != null ? `${far} mm` : '—'}</span></div>
            <div class="ui2-row"><span>Updated at</span><span class="tof-updated">${ready && value.updatedAt ? new Date(value.updatedAt).toLocaleTimeString('en-GB', { hour12: false }) : '—'}</span></div>
            <div class="ui2-row"><span>Sensor rate</span><span>${value.hz ? `${Math.round(value.hz)} Hz` : '—'}</span></div>
            ${value.sensor ? html`<div class="ui2-row"><span>Sensor</span><span>${value.sensor}</span></div>` : null}
          </div>
          <p class="ui2-small">Reading pauses while this page is hidden and starts again when you come back.</p>
          <button type="button" class="ui2-btn" style="align-self: flex-start" disabled=${off} onClick=${reload}>Reload</button>
        </section>
      </div>
    </div>
  </div>`;
}

// ================================================================ Camera
const LINKED = ['signaling', 'negotiating', 'receiving', 'playing'];
const STARTING = { loading: 'Reading the connection info…', connecting: 'Connecting to the camera…',
  signaling: 'Signaling connected, waiting for the video source…', negotiating: 'Setting up the video connection…',
  receiving: 'Video received, waiting for the first frame…' };
// camera-link.js reports "can't reach / lost the signaling" only as Chinese text; matched here just to show his
// canvas's words for that case (every other error is shown as camera-link wrote it, translated by i18n).
const signalingDown = (e) => typeof e === 'string' && (e.startsWith('连不上摄像头信令') || e.startsWith('摄像头信令连接断开'));

export function Ui2CameraPage({ api }) {
  const video = useRef(null), screen = useRef(null);
  const { config, connection, wanted, reconnect, stop } = useCameraSession({ api, video });
  const off = config?.power === 'off' || config?.power === 'absent';
  const absent = config?.power === 'absent';
  const power = usePower({ api, kind: 'camera', off, onDone: reconnect });
  const st = connection.state;
  const port = config?.signaling_port ?? 8443;
  // did this attempt get past signaling? (every attempt starts at 'loading')
  const reached = useRef(false);
  if (st === 'loading') reached.current = false;
  if (LINKED.includes(st)) reached.current = true;
  // frame rate from camera-link's frame counter (it updates about once a second while frames arrive)
  const [fps, setFps] = useState(null);
  const lastCount = useRef(null);
  useEffect(() => {
    if (st !== 'playing' || connection.frames == null) { lastCount.current = null; setFps(null); return; }
    const now = performance.now(), prev = lastCount.current;
    lastCount.current = { f: connection.frames, t: now };
    if (prev && connection.frames > prev.f && now > prev.t) setFps(Math.round(((connection.frames - prev.f) * 1000) / (now - prev.t)));
  }, [st, connection.frames]);

  const live = st === 'playing';
  const failed = !off && st === 'error';
  const paused = !off && !failed && !live && (!wanted || st === 'stopped' || st === 'hidden');
  const starting = !off && !failed && !live && !paused;
  const word = off ? 'camera off' : live ? 'live' : failed ? 'failed' : paused ? 'paused' : 'connecting';
  const chip = live ? 'ok' : failed ? 'warn' : '';
  const sigDown = failed && signalingDown(connection.error);
  const stage = off ? (absent
      ? ['Camera not found', 'No camera was found at boot, so the video service is off. Connect it and restart, or switch Camera on to scan again.']
      : ['Camera is off', 'Switch the camera on to start the video.'])
    : failed ? ['Waiting for a valid image', sigDown ? `Can't reach camera signaling port ${port}. Check mediad and the LAN connection.` : connection.error || 'The preview stopped.']
    : paused ? ['Preview paused', 'Press Start preview to watch.']
    : starting ? ['Connecting to the camera', STARTING[st] || ''] : null;

  const simulated = connection.producer?.simulated === true || connection.producer?.simulated === 'true';
  const sourceWord = (config?.source === 'camera' ? 'Camera' : config?.source === 'test' ? 'Test pattern' : 'Unknown') + (simulated ? ' · simulated device' : '');
  // studio/sensors.py's "no config file" error is already said by his note for that case, so it is not repeated;
  // every other config error shows on its own line (translated by i18n).
  const noConfig = !config?.error || config.error === '未找到摄像头来源配置，仍可尝试连接视频';
  const note = !config ? '' : config.source === 'test' ? 'The config uses a test pattern, so a playing video does not prove the real camera is connected.'
    : simulated ? 'The duck side marks this video as coming from a simulated device.'
    : config.auto?.camera_present === true ? 'The kernel found the IMX219 at boot. The preview shows whether the image is right.'
    : config.source === 'camera' || !noConfig ? 'The source comes from the read-only config. To know if the real camera works, check the actual image.'
    : 'The source comes from the read-only config, and no camera source config was found. Video still tries to connect. To know if the real camera works, check the actual image.';
  const sigWord = off ? 'Not checked' : LINKED.includes(st) ? 'Connected' : failed ? (reached.current ? 'Closed' : 'Not reachable') : 'Checking';
  const sigDot = off ? '' : LINKED.includes(st) ? 'ok' : failed && !reached.current ? 'warn' : '';
  const enlarge = () => { const el = screen.current?.querySelector('.camera-screen'); el?.requestFullscreen?.().catch(() => {}); };
  const row = (label, value, kind, hook = '') => html`<div class="ui2-row"><span>${label}</span><span class=${hook}><span class=${'ui2-dot ' + (kind || '')} aria-hidden="true"></span>${value}</span></div>`;
  return html`<div class="ui2-page camera-page" data-ours-theme="keep">
    <div class="ui2-page-head">
      <div><h1 class="ui2-h1">Camera</h1><p>See the duck's live video.</p></div>
      <span class=${'ui2-pill camera-status ' + chip} data-state=${st} aria-live="polite">Preview: ${word}</span>
    </div>
    ${failed ? html`<${Banner} title=${sigDown ? `Can't reach camera signaling port ${port}` : connection.error || 'The preview failed'}
      sub=${sigDown ? 'Check mediad and the LAN connection, then reconnect.' : 'Press Reconnect to try again.'}
      action=${html`<button type="button" class="ui2-btn" onClick=${reconnect}>Reconnect</button>`} />` : null}
    <div class="ui2-cols">
      <section class="ui2-card ui2-col-main" aria-label="Live video">
        <div class="ui2-card-head"><h2 class="ui2-h2">Live video</h2>
          <${Switch} on=${!off} label="Camera" disabled=${power.busy} onClick=${power.flip} />
          <${Switch} on=${false} label="Light" disabled=${true} title="No light is fitted yet. The RGB light is on order; this switch works once it is wired." /></div>
        ${power.error ? html`<p class="ui2-small" role="alert">${power.error}</p>` : null}
        <div class="ui2-video" ref=${screen}>
          ${live ? html`<span class="ui2-live-tag"><span class="ui2-dot ok" aria-hidden="true"></span>Live</span>` : null}
          <${CameraScreen} connection=${connection} video=${video} />
          ${stage ? html`<div class="ui2-video-msg" role="status"><b>${stage[0]}</b><span>${stage[1]}</span></div>` : null}
        </div>
        <div class="ui2-acts">
          <button type="button" class=${'ui2-btn camera-start' + (paused ? ' primary' : '')} disabled=${!paused} onClick=${reconnect}>Start preview</button>
          <button type="button" class="ui2-btn camera-stop" disabled=${!(live || starting)} onClick=${stop}>Stop preview</button>
          <button type="button" class="ui2-btn camera-reconnect" disabled=${off} onClick=${reconnect}>Reconnect</button>
          <button type="button" class="ui2-btn" disabled=${!live} onClick=${enlarge}>Enlarge</button>
        </div>
      </section>
      <div class="ui2-col-side">
        <section class="ui2-card" aria-label="Camera status">
          <h2 class="ui2-h2">Status</h2>
          <div class="ui2-rows">
            ${row('Camera', off ? (absent ? 'Not found' : 'Off') : 'On', off ? '' : 'ok')}
            ${row('Light', 'Not fitted yet', '')}
            ${row(`Signaling, port ${port}`, sigWord, sigDot)}
            ${row('Config source', config ? sourceWord : '—', '', 'camera-source')}
            ${row('Reception', live ? 'Receiving' : 'Waiting for a valid image', live ? 'ok' : '', 'camera-received')}
            ${row('Actual image', live ? `${connection.width} × ${connection.height}${fps ? ` · ${fps} fps` : ''}` : '—', live ? 'ok' : '', 'camera-size')}
          </div>
          ${note ? html`<p class="ui2-small">${note}</p>` : null}
          ${config?.error && !noConfig ? html`<p class="ui2-small">${config.error}</p>` : null}
          ${config?.auto?.note ? html`<p class="ui2-small">${config.auto.note}</p>` : null}
        </section>
        <section class="ui2-card" aria-label="Watch while driving">
          <h2 class="ui2-h2">Watch while you drive</h2>
          <p class="ui2-p">The same video shows in the Drive panel on the Controller page. Switch Camera on there to see it next to the pads.</p>
          <a class="ui2-btn" href="#/pad" style="align-self: flex-start">Open the Controller</a>
        </section>
      </div>
    </div>
  </div>`;
}
