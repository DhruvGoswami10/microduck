// 手柄页：两个虚拟摇杆 + 一排动作键。
//
// 协议完全照 web/pad.js 顶部那份说明，一条都没改：
//   sticks {mode, lx, ly, rx, ry, seq}  -1..1，x 向右、y 向下为正；按住时 10 Hz 发
//   stop {seq}                        松手发一次，后端按模式回中 / 停走
//   mode {mode, seq} / {mode, hb:true} 切模式 + 头/身体模式每秒报一次「还在」（后端 3 秒没听到就退出）
//   drive {open:true} / {on:false}     进出手柄区
// 后端 deadman：0.5 秒收不到摇杆帧就自己停，所以松手/断线都不会让鸭子一直走。
// ours ui2 2026-12-08 per Dhruv: rebuilt to his canvas (PhoneController portrait, Phone landscape). Duck state steps;
// Stand up / Walk / Stop / Sit down; four tabs (Skills, Sounds, Head, Routines) listing the duck's own motions (pad.motion,
// the same lists as the desktop Controller); three pads: Move (walk), Head (head mode while held, like the desktop Head
// pad) and Turn (a bar). The stick protocol above is unchanged. Replaced: the two-stick + mode switch layout, the
// fixed key grid with its green ring, and the long tips.
import { html, useState, useEffect, useRef, useCallback } from '../vendor/preact-htm.module.js';
import { link } from './link.js';
import { runAction, runOp, holdStart } from './actions.js';

const SEND_MS = 100;
const MODE_HB_MS = 1000;
const AUTO_WALK_MS = 4000;   // 站着但策略没跑时，替用户补一次「开始走」的冷却（后端 enable 要一两秒）
const ZERO_READS = { fb: 0, side: 0, turn: 0 };

// Where the duck is: 1 limp or sitting, 2 standing (walking policy off), 3 ready to walk (policy on).
// Same grouping as the desktop Controller's Duck state card (pad.js STATE_STEPS).
const STEPS = [[1, 'Limp'], [2, 'Standing'], [3, 'Ready to walk']];
export function stepOf(st) {
  if (!st) return 0;
  if (st.estop && st.estop.state === 'confirmed') return 1;
  const p = st.posture;
  if (p === 'policy' || p === 'walking') return 3;
  if (p === 'holding' || p === 'homing') return 2;
  if (['limp', 'sitting', 'commissioning', 'absent', 'starting', 'servo_session'].includes(p)) return 1;
  return 0;
}
export function stateLabel(st) {
  if (st?.posture === 'sitting' && !(st.estop && st.estop.state === 'confirmed')) return 'Sitting';
  return (STEPS.find((x) => x[0] === stepOf(st)) || [0, '—'])[1];
}

function hintOf(st, live) {
  if (!live || !st) return 'No state from the duck yet. The pads may not move it.';
  if (st.estop && st.estop.state === 'confirmed') return 'Servos let go. Hold the duck, then tap Stand up.';
  switch (st.posture) {
    case 'walking': return 'Walking. Let go of the pad and it stops.';
    case 'policy': return 'Walking. Pads and skills are live; release to stop.';
    case 'holding': return 'Standing. Tap Walk to unlock the pads and skills.';
    case 'homing': return 'Settling. Wait until it holds still.';
    case 'starting': return 'Standing up. Wait until it is steady.';
    case 'sitting': return 'Sitting. Tap Stand up, then Walk.';
    case 'limp': return 'Servos are slack. Hold the duck, then tap Stand up.';
    case 'servo_session': return 'Servos are being tuned. Standing and walking are off until you disconnect on the Servos page.';
    case 'commissioning': return 'Not calibrated yet. Finish setup in Studio on a computer first.';
    case 'absent': return 'The main program is not connected, so nothing answers the pads.';
    default: return '';
  }
}

/** Postures where a pad frame can't move the duck (policy off / servos slack / servos being tuned): say why once per press, send nothing */
function blockedWhy(st) {
  if (!st) return null;
  if (st.estop && st.estop.state === 'confirmed') return 'Servos let go: tap Stand up first.';
  switch (st.posture) {
    case 'sitting': return 'It is sitting: tap Stand up, then Walk.';
    case 'limp': return 'Servos are slack: tap Stand up first.';
    case 'servo_session': return 'Servos are being tuned: the pads are off for now.';
    case 'commissioning': return 'Not calibrated yet: finish setup in Studio on a computer first.';
    case 'absent': return 'The main program is not connected.';
    default: return null;
  }
}

/** One pad: press and drag, springs back on release. -1..1, x right / y down positive (same as the backend).
 *  shape 'bar' moves along x only (Turn). canStart() is asked on every press. */
function Stick({ label, cls, shape, dim, canStart, onDown, onChange, onEnd }) {
  const boxRef = useRef(null);
  const knobRef = useRef(null);
  const idRef = useRef(null);
  const [active, setActive] = useState(false);
  const bar = shape === 'bar';
  const move = (e) => {
    const box = boxRef.current;
    if (!box) return;
    const r = box.getBoundingClientRect();
    const kw = knobRef.current ? knobRef.current.offsetWidth : 0;
    const max = bar ? Math.max(1, r.width / 2 - kw / 2 - 4) : Math.min(r.width, r.height) / 2 * 0.68;
    let dx = e.clientX - (r.left + r.width / 2);
    let dy = bar ? 0 : e.clientY - (r.top + r.height / 2);
    if (bar) dx = Math.max(-max, Math.min(max, dx));
    else { const len = Math.hypot(dx, dy); if (len > max) { dx = dx / len * max; dy = dy / len * max; } }
    if (knobRef.current) knobRef.current.style.transform = `translate(${dx}px, ${dy}px)`;
    onChange(dx / max, dy / max);
  };
  const end = () => {
    if (idRef.current == null) return;
    idRef.current = null;
    setActive(false);
    if (knobRef.current) knobRef.current.style.transform = '';
    onEnd();
  };
  const down = (e) => {
    if (e.button > 0 || idRef.current != null) return;
    e.preventDefault();
    if (canStart && !canStart()) return;
    idRef.current = e.pointerId;
    setActive(true);
    try { boxRef.current.setPointerCapture(e.pointerId); } catch { /* 老浏览器 */ }
    if (onDown) onDown();
    move(e);
  };
  const up = (e) => { if (idRef.current != null && e.pointerId === idRef.current) end(); };
  return html`<div class=${'ui2-m-stick ' + (cls || '') + (bar ? ' bar' : '') + (dim ? ' dim' : '') + (active ? ' on' : '')}>
    <div class="cap">${label}</div>
    <div class="pad" ref=${boxRef} role="application" aria-label=${`${label} pad: press and drag`}
      onPointerDown=${down} onPointerMove=${(e) => { if (idRef.current === e.pointerId) move(e); }}
      onPointerUp=${up} onPointerCancel=${up} onLostPointerCapture=${up}>
      <div class="knob" ref=${knobRef}></div>
    </div>
  </div>`;
}

/** A routine: runs while pressed, stops on release (same rule as the desktop's hold buttons). */
function HoldItem({ item, onErr }) {
  const [held, setHeld] = useState(false);
  const cur = useRef(null);
  const clear = (h) => { if (cur.current === h) { cur.current = null; setHeld(false); } };
  const down = async (e) => {
    if (e.button > 0 || !item.ok || cur.current) return;
    e.preventDefault();
    try { e.currentTarget.setPointerCapture(e.pointerId); } catch { /* 老浏览器 */ }
    const h = { released: false, stop: null };
    cur.current = h; setHeld(true);
    const r = await holdStart(link, item.id, () => clear(h));
    if (!r.ok) { clear(h); onErr(r.error || `${item.label}: not started`); return; }
    h.stop = r.stop;
    if (h.released) r.stop();
  };
  const up = () => {
    const h = cur.current;
    if (!h) return;
    clear(h);
    h.released = true;
    if (h.stop) h.stop();
  };
  return html`<button type="button" class=${'ui2-m-item hold' + (held ? ' on' : '')} disabled=${!item.ok}
    title=${item.ok ? `Hold to run, release to stop${item.text ? `: ${item.text}` : ''}` : item.why || ''}
    onPointerDown=${down} onPointerUp=${up} onPointerCancel=${up} onLostPointerCapture=${up}
    onContextMenu=${(e) => e.preventDefault()}>${item.label}</button>`;
}

const TABS = [['skills', 'Skills'], ['sounds', 'Sounds'], ['head', 'Head'], ['routines', 'Routines']];

export function GamepadPage({ st, pad, live, say }) {
  const [mode, setModeView] = useState('drive');
  const [tab, setTab] = useState('skills');
  const [busy, setBusy] = useState(null);
  const [reads, setReads] = useState(ZERO_READS);
  const move = useRef({ x: 0, y: 0, on: false });
  const turn = useRef({ x: 0, on: false });
  const head = useRef({ x: 0, y: 0, on: false });
  const modeRef = useRef('drive');
  const wasOn = useRef(false);
  const stRef = useRef(st);
  stRef.current = st;
  const poseRef = useRef(null);
  poseRef.current = live ? st?.posture : null;
  const sayRef = useRef(say);
  sayRef.current = say;
  const limRef = useRef({ v: 0.3, w: 1.5 });
  limRef.current = { v: 0.3, w: 1.5, ...(pad?.virtual?.limits || {}) };
  const autoAt = useRef(0);                // 上次替用户补「开始走」的时刻：带冷却，别每帧打后端
  const nagged = useRef(false);            // 坐着 / 卸力时推摇杆：每次按下只说一遍
  // 给 actions.js 用的实时站姿：等策略开起来就按真实状态等，不用瞎猜秒数
  const ctxRef = useRef({ getPosture: () => poseRef.current });

  const switchMode = (next) => {
    if (modeRef.current === next) return;
    modeRef.current = next;
    setModeView(next);
    link.cmd('pad.op', { op: 'mode', mode: next, seq: link.nextPadSeq() }, 6000);
  };

  // 进手柄区：告诉后端「我来了」，离开时「我走了」。
  // ours ui2 2026-12-08 per Dhruv (bug): a new connection starts outside the pad area (pad_drive.new_conn), and
  // link.cmd fails at once while the socket is not open. Opening the phone straight onto the Controller (or a
  // reconnect) lost this "open", so the pads and routines were silently refused. Now it is sent again on every
  // connect while this page is up.
  useEffect(() => {
    const enter = () => {
      link.cmd('pad.op', { op: 'drive', open: true }, 8000);
      link.cmd('pad.op', { op: 'mode', mode: modeRef.current, seq: link.nextPadSeq() }, 6000);
    };
    if (link.status === 'open') enter();
    const off = link.on((m) => { if (m.t === '_status' && m.status === 'open') enter(); });
    autoAt.current = 0;
    return () => {
      off();
      poseRef.current = null;
      link.cmd('pad.op', { op: 'drive', on: false }, 8000);
    };
  }, []);

  // 摇杆：按住时 10 Hz 发整帧；全都松了就发一次 stop。头模式时只发 Head 那一个（左摇杆位：x 转头、y 抬头低头）
  useEffect(() => {
    const t = setInterval(() => {
      const headMode = modeRef.current === 'head';
      const on = headMode ? head.current.on : (move.current.on || turn.current.on);
      if (!on) {
        nagged.current = false;
        if (wasOn.current) {
          wasOn.current = false;
          setReads(ZERO_READS);
          link.cmd('pad.op', { op: 'stop', seq: link.nextPadSeq() }, 5000);
        }
        return;
      }
      // 坐着 / 没劲儿 / 在调舵机等等：后端收了也动不了。当场说一句，这时别发帧
      const why = blockedWhy(stRef.current);
      if (why) {
        if (!nagged.current) { nagged.current = true; sayRef.current(why, true); }
        return;
      }
      // 站着但策略没跑（holding）：这一帧会被 robotd 无视。替用户补一次「开始走」，免得他只看到「推了没反应」
      if (poseRef.current === 'holding' && performance.now() - autoAt.current > AUTO_WALK_MS) {
        autoAt.current = performance.now();
        link.cmd('pad.op', { op: 'walk' }, 20000);
      }
      wasOn.current = true;
      const f = headMode ? { lx: head.current.x, ly: head.current.y, rx: 0, ry: 0 }
        : { lx: move.current.x, ly: move.current.y, rx: turn.current.x, ry: 0 };
      link.cmd('pad.op', { op: 'sticks', mode: modeRef.current, ...f, seq: link.nextPadSeq() }, 5000);
      // what is being sent, by the backend's formula (pad_drive.sticks_to_intent; pad.js readout 'drive')
      const dz = (v) => (Math.abs(v) < 0.1 ? 0 : v);
      const L = limRef.current;
      setReads(headMode ? ZERO_READS : { fb: -dz(f.ly) * L.v, side: -dz(f.lx) * L.v, turn: -dz(f.rx) * L.w });
    }, SEND_MS);
    return () => { clearInterval(t); link.cmd('pad.op', { op: 'stop', seq: link.nextPadSeq() }, 5000); };
  }, []);

  // 头模式：每秒续一次命（后端 3 秒没听到就退回走路模式）
  useEffect(() => {
    if (mode === 'drive') return undefined;
    const t = setInterval(() => { link.cmd('pad.op', { op: 'mode', mode, hb: true, seq: link.nextPadSeq() }, 6000); }, MODE_HB_MS);
    return () => clearInterval(t);
  }, [mode]);

  const run = useCallback(async (key, fn) => {
    if (busy) return;
    setBusy(key);
    const out = await fn();
    setBusy(null);
    autoAt.current = 0;                     // 手动点过按钮，下次推摇杆允许再自动补一次
    if (out.ok) say(out.note || `Sent: ${out.cn}`); else say(out.error || `${out.cn}: not sent`, true);
  }, [busy, say]);
  const fire = (key) => run(key, () => runAction(link, key, ctxRef.current));
  // Stop is never queued behind another button (same rule as the desktop's Stop walking)
  const stopNow = async () => {
    const out = await runAction(link, 'stop', ctxRef.current);
    if (out.ok) say(out.note || 'Stopped'); else say(out.error || 'Stop: not sent', true);
  };

  const step = live ? stepOf(st) : 0;
  const m = pad?.motion || {};
  const B = m.buttons || {};
  const okB = (b) => !b || b.ok !== false;          // the backend's own yes / no when it sent one
  const btn = (key, label, on, primary, b) => html`<button type="button"
    class=${'ui2-btn' + (primary && on ? ' primary' : '') + (busy === key ? ' busy' : '')}
    disabled=${!on || (key !== 'stop' && Boolean(busy))} title=${b && b.ok === false ? b.why || '' : ''}
    onClick=${() => (key === 'stop' ? stopNow() : fire(key))}>${label}</button>`;
  const walkB = B.walk && B.walk.op === 'walk' ? B.walk : null;
  const items = {
    skills: (m.skills || []).map((x) => ({ key: 'sk:' + x.name, label: x.label, ok: x.ok, why: x.why || m.skills_why,
      go: () => runOp(link, { op: 'skill', name: x.name }, x.label) })),
    sounds: (m.sounds || []).map((x) => ({ key: 'so:' + x.tag, label: x.label, ok: x.ok, why: x.why,
      go: () => runOp(link, { op: 'sound', tag: x.tag }, x.label) })),
    // head motions and routines are named by `name` (pad_drive combo_row), skills and sounds by `label`
    head: (m.actions || []).map((x) => ({ key: 'hd:' + x.id, label: x.name, ok: x.ok, why: x.why,
      go: () => runAction(link, x.id, ctxRef.current) })),
    routines: (m.combos || []).map((x) => ({ key: 'rt:' + x.id, id: x.id, label: x.name, text: x.text, ok: x.ok, why: x.why, hold: true })),
  };
  const list = items[tab];
  const whys = [...new Set(list.filter((x) => !x.ok && x.why).map((x) => x.why))];
  const hint = !pad ? 'Waiting for the duck\'s list of motions…'
    : whys.length === 1 && list.every((x) => !x.ok) && step === 3 ? whys[0] : hintOf(st, live);
  const ready = step === 3;
  const headMode = mode === 'head';
  const fx = (v) => (Math.round(v * 100) / 100 || 0).toFixed(2);

  return html`<div class="ui2-m-ctl" data-ours-theme="keep">
    <ol class="ui2-m-steps" aria-label="Duck state">
      ${STEPS.map(([n, label]) => html`<li class=${n === step ? 'on' : ''} aria-current=${n === step ? 'step' : null}>${label}</li>`)}
    </ol>
    <div class="ui2-m-ctl-mid">
      <div class="ui2-m-acts">
        ${btn('stand', 'Stand up', step === 1 && okB(B.stand), true, B.stand)}
        ${btn('walk', 'Walk', step === 2 && okB(walkB), true, walkB)}
        ${btn('stop', 'Stop', step === 3, false, null)}
        ${btn('sit', 'Sit down', step >= 2 && okB(B.sit), false, B.sit)}
      </div>
      <div class="ui2-m-tabs" role="group" aria-label="Action group">
        ${TABS.map(([id, label]) => html`<button type="button" aria-pressed=${tab === id ? 'true' : 'false'} onClick=${() => setTab(id)}>${label}</button>`)}
      </div>
      <div class="ui2-m-items">
        ${list.map((x) => (x.hold
          ? html`<${HoldItem} key=${x.key} item=${x} onErr=${(t) => say(t, true)} />`
          : html`<button type="button" key=${x.key} class=${'ui2-m-item' + (busy === x.key ? ' on' : '')}
              disabled=${!x.ok || Boolean(busy)} title=${x.ok ? '' : x.why || ''} onClick=${() => run(x.key, x.go)}>${x.label}</button>`))}
        ${pad && !list.length ? html`<p class="ui2-small">${tab === 'skills' && m.skills_why ? m.skills_why : 'Nothing in this group on this duck.'}</p>` : null}
      </div>
      <p class="ui2-m-hint" aria-live="polite">${hint}${tab === 'routines' && list.length ? ' Routines run while you hold them.' : ''}</p>
    </div>
    <div class="ui2-m-ctl-left">
      <div class="ui2-m-reads num"><span>Forward/back <b>${fx(reads.fb)} m/s</b></span><span>Sideways <b>${fx(reads.side)} m/s</b></span></div>
      <${Stick} label="Move" cls="move" dim=${!ready}
        canStart=${() => !head.current.on}
        onChange=${(x, y) => { move.current = { x, y, on: true }; }}
        onEnd=${() => { move.current = { x: 0, y: 0, on: false }; }} />
    </div>
    <div class="ui2-m-ctl-right">
      <div class="ui2-m-reads num right"><span>Turn <b>${fx(reads.turn)} rad/s</b></span></div>
      <${Stick} label="Head" cls="head" dim=${!ready}
        canStart=${() => !move.current.on && !turn.current.on}
        onDown=${() => switchMode('head')}
        onChange=${(x, y) => { head.current = { x, y, on: true }; }}
        onEnd=${() => {
          head.current = { x: 0, y: 0, on: false };
          if (wasOn.current) { wasOn.current = false; link.cmd('pad.op', { op: 'stop', seq: link.nextPadSeq() }, 5000); }
          switchMode('drive');
        }} />
      <${Stick} label="Turn" cls="turn" shape="bar" dim=${!ready}
        canStart=${() => !head.current.on}
        onChange=${(x) => { turn.current = { x, on: true }; }}
        onEnd=${() => { turn.current = { x: 0, on: false }; }} />
    </div>
    ${headMode ? html`<p class="ui2-m-headnote" aria-live="polite">Head mode: drag to turn and tilt the head. Let go to walk again.</p>` : null}
  </div>`;
}
