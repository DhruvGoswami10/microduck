// 摄像头页：鸭子的视野。
//
// 画面走 WebRTC，信令由 camera-link.js 直接和 mediad 协商：
//   /api/camera 只告诉我们「信令端口是多少、视频来源是什么」。
// http 打开时直连 mediad 的 8443；https 打开时走同域的 /media-ws（nginx 转发到本机 8443）——
// 因为 https 页面里连明文 ws:// 会被浏览器当混合内容挡掉。
// 只转发 8000 的 SSH 隧道看不到画面——这是 mediad 的既有设计，不是这里的问题。
import { html, useState, useEffect, useRef, useCallback } from '../vendor/preact-htm.module.js';
import { CameraLink } from '../camera-link.js';
import { api } from './link.js';


export function CameraPage({ live, say }) {
  const videoRef = useRef(null);
  const camRef = useRef(null);
  const [info, setInfo] = useState(null);
  const [state, setState] = useState({ state: 'stopped', error: null, width: null, height: null, frames: 0 });
  const [starting, setStarting] = useState(false);

  const start = useCallback(async () => {
    if (starting) return;
    setStarting(true);
    let cfg = null;
    try { cfg = await api('/api/camera', undefined, 6000); }
    catch (e) { setState({ state: 'error', error: `读不到摄像头配置：${e.message}` }); setStarting(false); return; }
    if (cfg.status === 401) { setState({ state: 'error', error: '登录过期了，回上一页重新登录。' }); setStarting(false); return; }
    // 后端的只读接口都包了一层 {ok, data}，别把 data 里的字段当顶层字段用
    const d = cfg.data || cfg;
    setInfo(d);
    // 关着（你关的 / 开机没扫到）时后端不给信令端口：照实说，别报成「没给信令端口」
    if (d.power === 'off' || d.power === 'absent') {
      setState({ state: 'error', error: d.power === 'off' ? '摄像头已关闭，视频服务没开。到电脑版的摄像头页打开。'
        : '没扫到摄像头，视频服务没开。接好后重启。' });
      setStarting(false); return;
    }
    const port = d.signaling_port;
    if (!Number.isInteger(port)) { setState({ state: 'error', error: '后端没给信令端口。' }); setStarting(false); return; }

    camRef.current?.stop();
    const cam = new CameraLink({ video: videoRef.current, onState: (s) => setState(s) });
    camRef.current = cam;
    // https 下直连明文 8443 会被当混合内容挡掉，改走同域的 /media-ws 反代
    cam.start(port, location.protocol === 'https:' ? '/media-ws' : null);
    setStarting(false);
  }, [starting]);

  useEffect(() => {
    start();
    return () => { camRef.current?.stop(); camRef.current = null; };
    // 只在进页面时连一次：重连交给按钮，别跟着状态帧反复重连
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  // ours ui2 2026-12-08 per Dhruv: his canvas's phone Camera. Same connection logic; Stop / Start preview added
  // (stop closes the stream, start reconnects), light greyed until the LED is fitted.
  const playing = state.state === 'playing';
  const failed = state.state === 'error';
  const stopped = state.state === 'stopped';
  const word = playing ? 'live' : failed ? 'failed' : stopped ? 'paused' : 'connecting';
  const reason = state.error
    || (info && info.service_state && info.service_state !== 'ok' ? info.service_reason : null);
  const stop = () => { camRef.current?.stop(); setState((x) => ({ ...x, state: 'stopped', error: null })); };
  const row = (label, value, kind) => html`<div class="ui2-row"><span>${label}</span><span><span class=${'ui2-dot ' + (kind || '')} aria-hidden="true"></span>${value}</span></div>`;
  const linked = ['signaling', 'negotiating', 'receiving', 'playing'].includes(state.state);
  return html`<div class="ui2-m-page" data-ours-theme="keep">
    <div class="ui2-m-titlerow"><h1 class="ui2-m-h1">Camera</h1>
      <span class=${'ui2-pill ' + (playing ? 'ok' : failed ? 'warn' : '')} aria-live="polite">Preview: ${word}</span></div>
    <div class="ui2-m-video">
      <video ref=${videoRef} playsinline muted autoplay></video>
      ${playing ? html`<span class="ui2-live-tag"><span class="ui2-dot ok" aria-hidden="true"></span>Live</span>` : null}
      ${!playing ? html`<div class="ui2-m-video-msg">
        <b>${failed ? 'Waiting for a valid image' : stopped ? 'Preview paused' : 'Connecting to the camera…'}</b>
        <span>${state.error || (stopped ? 'Press Start preview to watch.' : '')}</span>
        ${reason && reason !== state.error ? html`<span class="ui2-small">${reason}</span>` : null}
      </div>` : null}
    </div>
    <div class="ui2-m-row">
      <button type="button" class="ui2-switch" role="switch" aria-checked=${!stopped ? 'true' : 'false'} onClick=${() => (stopped ? start() : stop())}>
        <span class="track" aria-hidden="true"></span>Camera ${stopped ? 'off' : 'on'}</button>
      <button type="button" class="ui2-switch" role="switch" aria-checked="false" disabled title="No light is fitted yet. The RGB light is on order.">
        <span class="track" aria-hidden="true"></span>Light off</button>
    </div>
    <button type="button" class=${'ui2-btn ui2-m-wide' + (stopped ? ' primary' : '')} disabled=${!stopped || starting} onClick=${start}>${starting ? 'Connecting…' : 'Start preview'}</button>
    <div class="ui2-m-two">
      <button type="button" class="ui2-btn" disabled=${stopped || failed} onClick=${stop}>Stop preview</button>
      <button type="button" class="ui2-btn" disabled=${starting} onClick=${start}>Reconnect</button>
    </div>
    <section class="ui2-m-card ui2-rows" aria-label="Camera status">
      ${row(`Signaling, port ${info?.signaling_port ?? 8443}`, linked ? 'Connected' : failed ? 'Not reachable' : stopped ? 'Not checked' : 'Checking', linked ? 'ok' : failed ? 'warn' : '')}
      ${row('Reception', playing ? `Receiving${state.width && state.height ? ` · ${state.width} × ${state.height}` : ''}` : 'Waiting for a valid image', playing ? 'ok' : '')}
      ${row('Config source', info?.source_label || '—', '')}
    </section>
    ${location.protocol === 'https:' ? html`<p class="ui2-small">Opened over https: the video signaling goes through /media-ws on the same address, so the browser does not block it.</p>` : null}
  </div>`;
}

