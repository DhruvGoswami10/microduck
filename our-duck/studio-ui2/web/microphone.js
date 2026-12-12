import { html, useEffect, useRef, useState } from './vendor/preact-htm.module.js';
import { MicrophoneSettings } from './settings-microphone.js';
import { TwoStep } from './confirm.js';

const LABELS = { onboard:'板载麦克风', external_j2:'外接 · 仅 J2', external_j9:'外接 · 仅 J9',
  external:'外接 · J2＋J9', both:'板载＋外接（J2＋J9）', bluetooth:'蓝牙耳机' };

// 蓝牙录音组件的状态；旧中控不回 component，退回看 available
function componentOf(bt) {
  if (!bt) return null;
  return bt.component || { state: bt.available ? 'ready' : 'unknown' };
}

export function MicrophonePage({ api }) {
  const [bt, setBt] = useState(null);
  const [audio, setAudio] = useState(null);
  const [devices, setDevices] = useState([]);
  const [searched, setSearched] = useState(false);
  const [busy, setBusy] = useState('');
  const [testBusy, setTestBusy] = useState(false);
  const [error, setError] = useState('');
  const [readError, setReadError] = useState('');
  const [btReadError, setBtReadError] = useState('');
  const [owned, setOwned] = useState(false);
  const [notice, setNotice] = useState('');
  const alive = useRef(true);
  const ownedTest = useRef(false);
  const running = useRef(false);
  const btEpoch = useRef(0);   // 蓝牙操作开始时加一：之前发出的状态读取作废，以操作返回值为准
  const compState = useRef(null);   // 蓝牙录音组件上一次的状态：装的时候轮询加快，装好时提示一次
  const btKick = useRef(() => {});
  function own(value) { ownedTest.current = value; if (alive.current) setOwned(value); }
  function showBt(data) {
    const next = componentOf(data)?.state ?? null, before = compState.current;
    compState.current = next;
    setBt(data);
    if (next === 'ready' && before && before !== 'ready') setNotice('蓝牙录音组件已装好，可以搜索耳机了。');
  }

  useEffect(() => {
    alive.current = true;
    let timer, controller, btTimer, btController, lastRenew = 0;
    // 麦克风/自测状态：平时 2 秒、自己开着自测时 0.7 秒；续期跟着它走，跟蓝牙状态互不影响
    async function refresh() {
      if (document.hidden || running.current) { timer = setTimeout(refresh, 1000); return; }
      const mine = controller = new AbortController();
      try {
        const microphone = await api('/api/microphone-test', undefined, 5000, mine.signal);
        if (!alive.current || mine.signal.aborted) return;
        if (!microphone.ok) throw Error(microphone.error || '无法读取麦克风状态');
        setAudio(microphone.data); setReadError('');
        if (ownedTest.current && !microphone.data.self_test) own(false);
        if (ownedTest.current && Date.now() - lastRenew > 8000) {
          lastRenew = Date.now();
          const renewed = await api('/api/microphone-test', { action:'keepalive' }, 5000);
          if (!renewed.ok) { own(false); throw Error(renewed.error || '复读自测已结束'); }
        }
      } catch (e) {
        if (alive.current && !mine.signal.aborted) { setAudio(null); setReadError(e.message || '状态读取失败，请重试'); }
      } finally {
        if (alive.current && controller === mine) timer = setTimeout(refresh, ownedTest.current ? 700 : 2000);
      }
    }
    // 蓝牙状态每次都要起一次 root 小助手：进页面、切回可见时读一次，之外 10 秒一次（装组件期间 2 秒）；操作进行中不读
    async function refreshBt() {
      if (document.hidden || running.current) { btTimer = setTimeout(refreshBt, 10000); return; }
      const mine = btController = new AbortController(), epoch = btEpoch.current;
      try {
        const bluetooth = await api('/api/voice-bluetooth', undefined, 12000, mine.signal);
        if (!alive.current || mine.signal.aborted || epoch !== btEpoch.current) return;
        if (!bluetooth.ok) throw Error(bluetooth.error || '无法读取语音蓝牙状态');
        showBt(bluetooth.data); setBtReadError('');
      } catch (e) {
        if (alive.current && !mine.signal.aborted && epoch === btEpoch.current) {
          setBt(null); setBtReadError(e.message || '语音蓝牙状态读取失败，请重试');
        }
      } finally {
        if (alive.current && btController === mine)
          btTimer = setTimeout(refreshBt, compState.current === 'installing' ? 2000 : 10000);
      }
    }
    btKick.current = () => { clearTimeout(btTimer); btController?.abort(); refreshBt(); };
    function stopOwned() {
      if (ownedTest.current) {
        own(false);
        api('/api/microphone-test', { action:'stop' }, 5000).catch(() => {});
      }
    }
    function visibility() {
      if (document.hidden) stopOwned();
      else {
        clearTimeout(timer); controller?.abort(); refresh();
        clearTimeout(btTimer); btController?.abort(); refreshBt();
      }
    }
    document.addEventListener('visibilitychange', visibility);
    refresh(); refreshBt();
    return () => {
      alive.current = false; clearTimeout(timer); controller?.abort(); clearTimeout(btTimer); btController?.abort();
      document.removeEventListener('visibilitychange', visibility); stopOwned();
    };
  }, [api]);

  async function bluetooth(action, address) {
    if (running.current) return;
    running.current = true; btEpoch.current++; setBusy(action); setError(''); setNotice('');
    try {
      const result = await api('/api/voice-bluetooth', address ? { action, address } : { action }, 90000);
      if (!result.ok) throw Error(result.error || '语音蓝牙操作失败');
      if (!alive.current) return;
      showBt(result.data); setBtReadError('');
      if (action === 'scan') { setDevices(result.data.devices || []); setSearched(true); }
      else if (action === 'disconnect' || action === 'forget') {
        if (action === 'forget') setDevices(rows => rows.filter(d => d.address !== address));
        else setDevices(rows => rows.map(d => d.address === address ? { ...d, connected:false, microphone_ready:false } : d));
        const source = LABELS[result.data.microphone_source];
        setNotice((action === 'forget' ? '已忘记耳机，需要重新搜索配对。' : '耳机已断开，配对已保留，可直接重新连接。')
          + (source ? `当前收音：${source}。` : ''));
      }
      else {
        setDevices(rows => rows.map(d => d.address === result.data.configured?.address
          ? { ...d, ...result.data.configured } : d));
        setNotice('通话服务已连接，已选择蓝牙输入。开启监听或复读自测后开始收音。');
      }
    } catch (e) { if (alive.current) setError(e.message || '语音蓝牙操作失败'); }
    finally { running.current = false; if (alive.current) setBusy(''); }
  }

  // 装蓝牙录音组件：中控在后台装，这里马上返回，之后靠轮询看结果
  async function installComponent() {
    if (running.current) return;
    running.current = true; btEpoch.current++; setBusy('install'); setError(''); setNotice('');
    try {
      const result = await api('/api/voice-components', { action:'install' }, 10000);
      if (!result.ok) throw Error(result.error || '蓝牙录音组件没有开始安装');
      if (!alive.current) return;
      const component = { ...componentOf(bt), ...result.data };
      compState.current = component.state;
      setBt(value => ({ ...value, component }));
    } catch (e) { if (alive.current) setError(e.message || '蓝牙录音组件没有开始安装'); }
    finally {
      running.current = false;
      if (alive.current) { setBusy(''); btKick.current(); }
    }
  }

  async function selfTest(action) {
    if (testBusy || running.current) return;
    setTestBusy(true); setError(''); setNotice('');
    try {
      const result = await api('/api/microphone-test', { action }, 8000);
      if (!result.ok) throw Error(result.error || '复读自测未完成');
      if (action === 'start') {
        own(true);
        if (!alive.current) {
          own(false);
          api('/api/microphone-test', { action:'stop' }, 5000).catch(() => {});
          return;
        }
      } else own(false);
      if (alive.current) {
        setAudio(result.data);
        if (action === 'stop') setNotice('复读自测已停止，已恢复原来的语音设置。');
      }
    } catch (e) { if (alive.current) setError(e.message || '复读自测未完成'); }
    finally { if (alive.current) setTestBusy(false); }
  }

  const connected = bt?.configured;
  const component = componentOf(bt);
  const componentReady = component?.state === 'ready';
  const installing = component?.state === 'installing';
  const btBlocked = !!busy || installing;
  const level = audio?.microphone_level_dbfs;
  const active = !!audio?.self_test;
  const btSelected = audio?.microphone_source === 'bluetooth';
  const capture = audio?.capture_state;
  const captureText = capture === 'recovering' ? '收音中断，正在恢复…'
    : capture === 'failed' ? '录音失败，请重试' : capture === 'starting' ? '正在等待音频数据…'
    : active && capture === 'active' ? '正在收音与回放' : active ? '自测已开启，等待音频状态' : '自测未开启';
  // ours ui2 2026-12-08 per Dhruv: his canvas's "Microphone" artboard. Same reads, writes and self-test rules as before.
  // "Check devices" (listen on J2 / J9, chirp the speaker) needs a voice-service probe that does not exist yet: shown
  // greyed with that reason instead of pretending.
  const down = !audio && !!readError;
  const SRC_EN = { onboard: 'Onboard mic', external_j2: 'External · J2 only', external_j9: 'External · J9 only',
    external: 'External · J2+J9', both: 'Onboard + external (J2+J9)', bluetooth: 'Bluetooth headset' };
  const srcEn = SRC_EN[audio?.microphone_source] || 'Waiting for confirmation';
  const inUse = { onboard: ['onboard'], bluetooth: ['bt'], external_j2: ['j2'], external_j9: ['j9'], external: ['j2', 'j9'], both: ['onboard', 'j2', 'j9'] }[audio?.microphone_source] || [];
  // ours ui2 2026-12-09 per Dhruv's review: his device tiles carry a mic / Bluetooth / speaker icon and "In use" on the right
  const DEV_ICON = {
    mic: html`<svg class="ui2-i" viewBox="0 0 24 24" aria-hidden="true"><rect x="9" y="2" width="6" height="12" rx="3"></rect><path d="M5 11a7 7 0 0 0 14 0M12 18v4"></path></svg>`,
    bt: html`<svg class="ui2-i" viewBox="0 0 24 24" aria-hidden="true"><path d="m7 7 10 10-5 5V2l5 5L7 17"></path></svg>`,
    spk: html`<svg class="ui2-i" viewBox="0 0 24 24" aria-hidden="true"><path d="M11 5 6 9H3v6h3l5 4z"></path><path d="M15.5 8.5a5 5 0 0 1 0 7M18.5 5.5a9 9 0 0 1 0 13"></path></svg>`,
  };
  const btWord = !bt ? 'Not checked' : connected?.microphone_ready ? 'Connected' : connected?.paired ? 'Paired, not connected' : 'Not paired';
  const devRows = [
    ['onboard', 'Mic · built in', 'Onboard mic', down ? 'Not checked' : audio ? 'Detected' : 'Not checked', !down && !!audio, 'Seen by the system'],
    ['j2', 'Mic · port J2', 'External mic J2', 'Not checked', false, 'Checked by listening'],
    ['j9', 'Mic · port J9', 'External mic J9', 'Not checked', false, 'Checked by listening'],
    ['bt', 'Mic · Bluetooth', connected?.name || 'Bluetooth headset', btWord, !!connected?.microphone_ready, 'Seen by the system'],
    ['spk', 'Speaker', 'Duck speaker', 'Not checked', false, 'Checked with a chirp'],
  ];
  const lvl = active && Number.isFinite(level) ? level : null;
  const bars = Math.max(0, Math.min(32, lvl == null ? 0 : Math.round(((lvl + 60) / 60) * 32)));   // -60 dBFS = 0 bars, 0 dBFS = 32
  const btStatus = busy === 'pair' || busy === 'connect' ? '正在连接通话麦克风…'
    : busy === 'disconnect' ? '正在断开耳机…' : busy === 'forget' ? '正在移除耳机配对…'
    : !bt ? 'Connection status unconfirmed' : btSelected && capture === 'failed' ? '耳机已连接，录音失败'
    : btSelected && capture === 'recovering' ? '正在恢复蓝牙收音…'
    : connected?.microphone_ready ? btSelected && capture === 'active' ? '正在接收蓝牙音频' : '通话服务已连接，等待开启收音'
    : connected?.paired ? '耳机已配对，通话麦克风未连接' : 'No headset connected';
  return html`<div class="ui2-page ui2-mic microphone-page" data-ours-theme="keep">
    <div class="ui2-page-head">
      <div><h1 class="ui2-h1">Microphone</h1><p>See which mics and speaker are connected, choose the mic input, and hear the real playback from the duck's speaker.</p></div>
      <span class=${'ui2-pill ' + (down ? 'warn' : audio ? 'ok' : '')} aria-live="polite">Voice service: ${down ? 'not reachable' : audio ? 'connected' : 'checking'}</span>
    </div>
    ${down ? html`<section class="ui2-banner" aria-label="Voice service problem">
      <svg class="ui2-i" viewBox="0 0 24 24" aria-hidden="true"><path d="M12 4 2.5 20h19z"></path><path d="M12 10v5M12 17.5h.01"></path></svg>
      <div><b>Can't reach the voice service</b><span>Check duck-echo on the board. The input, Bluetooth and the self-test below wait for it. (${readError})</span></div>
      <button type="button" class="ui2-btn" onClick=${() => location.reload()}>Retry</button></section>` : null}
    <section class="ui2-card" aria-label="Connected devices">
      <div class="ui2-card-head"><h2 class="ui2-h2">Connected devices</h2>
        <span class="ui2-pill">${down ? 'Waiting for the voice service' : 'Ports not checked yet'}</span>
        <button type="button" class="ui2-btn" disabled title="Needs a check in the voice service (listen on J2 and J9, chirp the speaker). It is not built yet.">Check devices</button></div>
      <div class="ui2-mic-devs">
        ${devRows.map(([id, where, name, status, good, how]) => html`<div class="ui2-mic-dev">
          <span class="ui2-small ui2-mic-where">${DEV_ICON[id === 'bt' ? 'bt' : id === 'spk' ? 'spk' : 'mic']}<span>${where}</span>${id === 'spk' || inUse.includes(id) ? html`<b class="ui2-mic-use">In use</b>` : null}</span>
          <b>${name}</b>
          <span class="ui2-mic-st"><span class=${'ui2-dot' + (good ? ' ok' : '')} aria-hidden="true"></span>${status}</span>
          <span class="ui2-small">${how}</span></div>`)}
      </div>
      <p class="ui2-small">The system can see the sound card and Bluetooth headsets by itself. A mic on J2 or J9 and the speaker carry no ID, so Check devices will listen on each port for a moment and play a short chirp to hear whether they respond. That check is not built yet.</p>
    </section>
    <div class="ui2-cols">
      <div class="ui2-col-main">
        <${MicrophoneSettings} api=${api} blocked=${!!busy || testBusy} />
        <section class="ui2-card microphone-panel" aria-label="Voice Bluetooth">
          <div class="ui2-card-head"><h2 class="ui2-h2" id="voice-bluetooth-title">Voice Bluetooth</h2><span class="ui2-pill" role="status">${btStatus}</span></div>
          <p class="ui2-p">Put the headset in pairing mode, close to the duck. Once it is connected, sound comes in through the headset mic and still plays from the duck's speaker.</p>
          <div class="ui2-acts">
            <button type="button" class="ui2-btn" disabled=${btBlocked || active || !componentReady}
              onClick=${() => bluetooth('scan')}>${busy === 'scan' ? 'Searching for headsets…' : 'Search for Bluetooth headsets'}</button>
          </div>
          ${btReadError ? html`<p class="ui2-warn" role="alert">${btReadError}</p>` : null}
          ${installing ? html`<p class="ui2-small" role="status">正在安装蓝牙录音组件，大约半分钟…</p>` : null}
          ${component && !componentReady && !installing ? html`
            <p class="ui2-small">${component.state === 'stopped'
              ? '系统里已经有蓝牙录音组件，但耳机通话麦克风的服务没开。点一下就按耳机麦克风配好并启动，大约半分钟；安装时别让鸭子走路。'
              : '蓝牙录音组件还没装上。不用联网，点一下就装，大约半分钟；安装时别让鸭子走路。'}</p>
            ${component.waiting ? html`<p class="ui2-small" role="status">${component.waiting}${component.auto ? '。条件满足后会自动安装。' : '。'}</p>` : null}
            ${component.error ? html`<p class="ui2-warn" role="alert">上次安装没成功：${component.error}</p>` : null}
            <div class="ui2-acts">
              <button type="button" class="ui2-btn" disabled=${!!busy} onClick=${installComponent}>${busy === 'install' ? '正在开始安装…'
                : component.error ? '重新安装' : '安装蓝牙录音组件'}</button>
            </div>` : null}
          ${connected ? html`<div class="voice-device-row ui2-mic-row">
            <div><b>${connected.name}</b><p class="ui2-small num">${connected.microphone_ready ? '已配对 · 已连接 · 通话服务就绪'
              : connected.paired ? '已配对 · 等待连接' : '已保存的耳机'}</p></div>
            <div class="ui2-acts">
              <button type="button" class="ui2-btn" disabled=${btBlocked || active} onClick=${() => bluetooth('connect', connected.address)}>连接并使用</button>
              <button type="button" class="ui2-btn" disabled=${btBlocked || !connected.connected} onClick=${() => bluetooth('disconnect', connected.address)}>断开连接</button>
              <${TwoStep} label="忘记耳机" ask="确认忘记" cls="ui2-btn" disabled=${btBlocked} onConfirm=${() => bluetooth('forget', connected.address)} />
            </div>
          </div>` : null}
          ${connected ? html`<p class="ui2-small">断开会保留配对；忘记后需要重新配对。当前使用蓝牙收音时，会先停止自测并切回板载输入。</p>` : null}
          ${devices.length ? html`<ul class="voice-device-list ui2-mic-list" aria-label="搜索到的语音蓝牙设备">
            ${devices.map(d => html`<li key=${d.address} class="voice-device-row ui2-mic-row">
              <div><b>${d.name}</b><p class="ui2-small num">${d.address}${d.paired ? ' · 已配对' : ''}</p></div>
              <button type="button" class="ui2-btn" disabled=${btBlocked || active}
                onClick=${() => bluetooth(d.paired ? 'connect' : 'pair', d.address)}>${d.paired ? '连接并使用' : '配对并使用'}</button>
            </li>`)}
          </ul>` : searched ? html`<p class="ui2-small">未搜到支持通话麦克风的耳机。请重新进入配对模式，再搜索一次。</p>` : null}
          ${active ? html`<p class="ui2-small">停止复读自测后，可以搜索或连接其他耳机。</p>` : null}
        </section>
      </div>
      <section class="ui2-card ui2-col-side microphone-panel" aria-label="Echo self-test">
        <div class="ui2-card-head"><h2 class="ui2-h2" id="microphone-test-title">Echo self-test</h2>
          <span class=${'ui2-pill ' + (active ? 'ok' : '')}>${active ? 'Self-test running' : 'Self-test off'}</span></div>
        <p class="ui2-p">Speak into the selected mic and the duck's speaker plays it back as is. Motion voice commands are paused during the self-test.</p>
        <div class="ui2-mic-meter-box">
          <div class="ui2-mic-meter-top"><b>Mic input level</b><span class="ui2-small">Current mic input: <b>${srcEn}</b></span></div>
          <div class="ui2-mic-meter" role="img" aria-label="Mic input level meter">
            ${Array.from({ length: 32 }, (_, i) => html`<span class=${i < bars ? (i < 20 ? 'g' : i < 28 ? 'y' : 'r') : ''}></span>`)}
          </div>
          <span class="ui2-small num" aria-live="polite">${lvl != null ? `Input level ${lvl.toFixed(1)} dBFS · speak now, the duck plays it back` : 'Start the self-test to see the mic input level'}</span>
          <meter hidden min="-96" max="0" value=${lvl ?? -96} aria-label="麦克风输入电平"></meter>
        </div>
        <div class="ui2-acts">
          <button type="button" class=${'ui2-btn' + (!busy && !testBusy && audio && !active ? ' primary' : '')} disabled=${!!busy || testBusy || !audio || active}
            onClick=${() => selfTest('start')}>${audio?.error || capture === 'failed' ? 'Retry echo self-test' : 'Start echo self-test'}</button>
          <button type="button" class="ui2-btn" disabled=${testBusy || !(active || owned)} onClick=${() => selfTest('stop')}>Stop self-test</button>
          <span class="ui2-small" role="status">${testBusy ? '正在切换自测状态…' : captureText}</span>
        </div>
        <p class="ui2-small">After each sentence, wait for the duck to finish playing it back before saying the next. Stopping the self-test or leaving this page restores the original voice settings.</p>
        ${audio?.error ? html`<p class="ui2-warn" role="alert">${audio.error}</p>` : null}
        ${audio?.notice && !audio?.error ? html`<p class="ui2-small microphone-notice" role="status">${audio.notice}</p>` : null}
      </section>
    </div>
    ${notice && !audio?.error ? html`<p class="ui2-small microphone-notice" role="status">${notice}</p>` : null}
    ${(error || readError) && !down ? html`<p class="ui2-warn" role="alert">${error || readError}</p>` : null}
  </div>`;
}

