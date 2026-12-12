import { html, useEffect, useRef, useState } from './vendor/preact-htm.module.js';
import { audioLabel, rhythmLabel } from './audio-ui-state.js';

const DENOISE = [['off', '关'], ['low', '低'], ['moderate', '中'], ['high', '高'], ['very-high', '最高']];
const CMD_CN = { sit: '坐下', stand: '站起来', walk: '走一小步', stop: '停下',
  roulade: '前滚翻', ground_pick: '低头捡东西', chirp: '叫一声', greet: '打招呼',
  nod: '点头', shake: '摇头', tilt: '歪头' };

export function AudioInteraction({ pad, link, activity }) {
  const status = pad?.audio;
  const [active, setActive] = useState(activity.active);
  const [pending, setPending] = useState(false);
  const [error, setError] = useState(null);
  const alive = useRef(false), busy = useRef(false);
  useEffect(() => {
    alive.current = true;
    const off = activity.subscribe(({active:value}) => setActive(value));
    return () => { alive.current = false; off(); };
  }, [activity]);
  const change = async values => {
    if (busy.current || !activity.active || link.status !== 'open') return;
    busy.current = true; setPending(true); setError(null);
    try {
      const response = await link.cmd('pad.op', {op:'audio', ...values}, 2500);
      if (alive.current && !response?.ok) setError(response?.reason || response?.error || '语音开关没有完成');
    } catch (err) {
      if (alive.current) setError(err?.message || '语音连接中断');
    } finally {
      busy.current = false;
      if (alive.current) setPending(false);
    }
  };
  const ready = active && link.status === 'open' && !pending;
  // ours ui2 2026-12-09 per Dhruv's review: his "Voice and music" card: title with the state pill, one line when the
  // service is away, the three buttons (AI chat, listen, music), then echo / noise when the service is there, and the
  // help folded under one link. Same switches and messages as before.
  const pill = !status?.available ? 'warn' : status?.listening ? 'ok' : '';
  return html`<section id="audio-interaction" class="pd-motion ui2-voice" aria-label="语音与音乐互动">
    <div class="ui2-card-head"><h2 class="ui2-h2">Voice and music</h2>
      <span class=${'ui2-pill ' + pill} role="status" data-audio-listening=${!!status?.listening}>${audioLabel(status)}</span>
    </div>
    ${!status?.available ? html`<p class="ui2-p">${status?.why || '等待语音服务连接'}</p>` : null}
    <div class="ui2-acts">
      <a class="ui2-btn" href="#/settings/ai" data-ai-link>Set up AI chat</a>
      <button type="button" class=${'ui2-btn' + (status?.listening ? '' : '')} data-audio="listening"
        disabled=${!ready || !status?.available} onClick=${() => change({listening:!status?.listening})}>
        ${status?.listening ? 'Stop listening' : 'Start listening'}</button>
      <button type="button" class="ui2-btn" data-audio="music" disabled=${!ready || !status?.available}
        onClick=${() => change({music:!status?.music})}>${status?.music ? 'Leave music mode' : 'Listen to music'}</button>
      ${'echo' in (status || {}) ? html`<button type="button" class=${'ui2-btn' + (status.echo ? ' primary' : '')} data-audio="echo"
        aria-pressed=${!!status.echo} disabled=${!ready || !status?.available}
        title="开着：没认出口令的话，鸭子用变调的鸭子声复读一遍；口令照常执行"
        onClick=${() => change({echo:!status.echo})}>${status.echo ? '复读：开' : '复读：关'}</button>` : null}
      ${'denoise' in (status || {}) ? html`<label class="audio-denoise ui2-small" title="麦克风降噪：越高底噪越小，人声也越容易发闷；口令认不准就往低调">
        降噪 <select data-audio="denoise" value=${status.denoise} disabled=${!ready || !status?.available}
          onChange=${event => change({denoise:event.target.value})}>
          ${DENOISE.map(([value, label]) => html`<option value=${value} selected=${status.denoise === value}>${label}</option>`)}
        </select></label>` : null}
    </div>
    ${error || status?.error ? html`<p class="motion-error" role="alert">${error || status.error}</p>` : null}
    ${status?.available && status?.voice_ready === false && !status?.error
      ? html`<p class="motion-error" role="alert">语音识别还没准备好（模型加载中或没装好；稍等十几秒，一直这样就看一眼 duck-echo 日志）。</p>`
      : null}
    ${status?.last?.accepted === false
      ? html`<p class="motion-error" role="alert">最近一次「${CMD_CN[status.last.command] || status.last.command}」没成功${status.last.reason ? `：${status.last.reason}` : ''}</p>`
      : null}
    ${status?.listening && status?.music ? html`<p class="pd-small-p" data-audio-rhythm>${rhythmLabel(status.rhythm)}</p>
      <p class="pd-small-p">手机或音箱在旁边放歌，可以问“感觉怎么样”“喜欢这种歌吗”。
      叫声按近期节奏感觉变化；低置信度时会用询问声回应。音乐模式暂不执行坐站口令或复读整首歌。</p>` : null}
    ${/* ours ui2 2026-12-08 per Dhruv: his Controller shows one line and a link here; the full help folds open */ ''}
    <details class="ui2-help"><summary><span class="ui2-small">Voice commands are spoken in Chinese.</span> <span class="ui2-link">See the commands and how listening works</span></summary>
    <p class="pd-small-p motion-note">R3 按一下开启并短叫一声，再按一下关闭；提示声后稍停再说话。
      日常口令是“坐下”“站起来”“停”“点头”“摇头”“歪头”“前滚翻”“低头捡东西”“叫一声”“打招呼”，
      执行后用叫声确认。${status?.echo ? '复读开着：不是口令的话，鸭子用变调的鸭子声复读一遍。'
        : '普通话语不会原样播放；想让鸭子学你说话，点「复读」打开。'}</p>
    <p class="pd-small-p motion-note">监听会持续到关闭。听音乐后，先关闭实体手柄、站稳并点“开始走”，
      再保持网页在前台并停留在遥控区，点下面的“随乐律动”。头部会小幅跟拍；身体跟随效果取决于运动模型。
      独立随乐律动开启后，失焦、切后台、滚出遥控区或切换站内页面仍会继续；关闭网页或连接断开会停止。
      返回页面可停止律动。录制和录制中的随乐律动仍需保持前台和遥控区可见，离开后停止。</p></details>
  </section>`;
}
