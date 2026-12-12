import { html, useEffect, useRef, useState } from './vendor/preact-htm.module.js';


export function MicrophoneSettings({ api, blocked = false }) {
  const [data, setData] = useState(null);
  const [readError, setReadError] = useState('');
  const [writeError, setWriteError] = useState('');
  const [saving, setSaving] = useState(false);
  const select = useRef(null);

  useEffect(() => {
    let timer, flight, writing = false;
    async function refresh(source) {
      if (document.hidden || writing) return;
      clearTimeout(timer);
      flight?.abort();
      const ctl = new AbortController();
      flight = ctl;
      writing = source !== undefined;
      if (writing) {
        setSaving(true);
        setWriteError('');
      }
      let delay = writing ? 250 : 4000;
      try {
        const result = await api('/api/microphone', writing ? { source } : undefined,
          writing ? 15000 : 2500, ctl.signal);
        if (ctl.signal.aborted) return;
        if (!result.ok || !result.data) throw Error(result.error || '无法读取麦克风设置。');
        setData(result.data);
        setReadError('');
        delay = result.data.listening ? 750 : 2000;
      } catch (error) {
        if (ctl.signal.aborted) return;
        setData(null);
        if (writing) setWriteError(error.message || '切换麦克风失败。');
        else setReadError(error.message || '无法读取麦克风设置。');
      } finally {
        if (flight === ctl) {
          flight = null;
          writing = false;
          setSaving(false);
          if (!document.hidden) timer = setTimeout(refresh, delay);
        }
      }
    }
    function visibilityChanged() {
      clearTimeout(timer);
      if (writing) return;
      flight?.abort();
      flight = null;
      setData(null);
      if (!document.hidden) refresh();
    }
    select.current = refresh;
    document.addEventListener('visibilitychange', visibilityChanged);
    refresh();
    return () => {
      select.current = null;
      clearTimeout(timer);
      flight?.abort();
      flight = null;
      document.removeEventListener('visibilitychange', visibilityChanged);
    };
  }, [api]);

  const level = data?.microphone_level_dbfs;
  // ours ui2 2026-12-08 per Dhruv: his canvas's "Microphone input" card. Same sources and the same write path.
  const SUBS = { onboard: "The duck's own mic", bluetooth: 'Pair it below first', external_j2: 'J9 is turned off',
    external_j9: 'J2 is turned off', external: 'Only when you need both ports', both: 'All three together' };
  const EN = { onboard: 'Onboard mic', bluetooth: 'Bluetooth headset', external_j2: 'External · J2 only', external_j9: 'External · J9 only',
    external: 'External · J2+J9', both: 'Onboard + external (J2+J9)' };
  const order = ['onboard', 'bluetooth', 'external_j2', 'external_j9', 'external', 'both'];
  const errs = [...new Set([writeError, readError, data?.error].filter(Boolean))];
  return html`<section class="ui2-card microphone-settings" aria-label="Microphone input">
    <div class="ui2-card-head"><h2 class="ui2-h2" id="microphone-title">Microphone input</h2>
      <span class="ui2-pill">${saving ? 'Switching input…' : data?.microphone_source ? 'Current input: ' + EN[data.microphone_source] : 'Current input not confirmed'}</span></div>
    <div class="ui2-radios microphone-sources" role="radiogroup" aria-label="Microphone input">
      ${order.map((source) => html`<button type="button" key=${source} role="radio" class="ui2-radio"
        aria-checked=${data?.microphone_source === source ? 'true' : 'false'} disabled=${blocked || saving || !data}
        onClick=${() => select.current?.(source)}><span class="dot" aria-hidden="true"><span></span></span>
        <span class="t"><b>${EN[source]}</b><span class="ui2-small">${SUBS[source]}</span></span></button>`)}
    </div>
    ${data ? html`<p class="ui2-small num">${data.capture_state === 'failed' ? 'Recording stopped: retry the self-test below'
      : data.capture_state === 'recovering' ? 'Recovering the input…' : !data.listening ? 'Listening is off' : Number.isFinite(level)
      ? `Input level ${level.toFixed(1)} dBFS` : 'Listening, waiting for the input level…'}</p>` : null}
    ${errs.length ? html`<p class="ui2-warn" role="alert">${errs.join(' ')}</p>` : null}
    <p class="ui2-small">With only one external mic, choose its port and the other port is turned off. For a Bluetooth headset, pair it first and connect its call mic. Your choice is kept after a restart.</p>
    <details class="ui2-help"><summary><span class="ui2-link">Compare pickup distance</span></summary>
      <p class="ui2-small">在总览的「语音与音乐互动」开启监听。外接麦放在壳外，避开风扇出风口。保持风扇正常运转，先看不说话时的电平，再在 0.5 米、1 米、2 米处用平常音量说“叫一声”。每处试 5 次，两次间等鸭子回应完。</p>
      <p class="ui2-small">要比较的输入各试一轮，保持位置、朝向和风扇转速一致。记下每处成功回应的次数，例如“外接，2 米，4/5”。可以把至少成功 4 次的最远距离当作本机参考距离，2 米仍稳定就继续往后测。</p>
    </details>
  </section>`;
}

