// 舵机页：servo-web 整个收进 Studio（用户 10-18：「舵机这个工具就是把外部的工具合进去，一模一样」）。
//
// 布局（用户 10-18：「布局写得不好」「每个都没对齐乱乱的」「单颗中位校准就够了，别的用不上」）：
// - 左边：3D 固定在屏幕上（往下滚也不跑），下面一张「常用」卡：一键校准、撤销、去官方姿势、全部保持 / 松开、停；
// - 右边：15 颗按左腿 / 右腿 / 头颈分三组，所有行同一套固定列宽、有表头，上下对齐；
//   点一行才展开电压、负载、电流、偏移、P/D、方向 ±；
// - 最下面折叠的「更多」：运动方式、存的姿态、高级工具（导出寄存器、改 ID……）、日志。
// 没接管总线时数据来自主程序，只能看；点「开始调舵机」才由 Studio 接管总线（主程序停、手柄不能用）。
// 后端是 studio/servo_ops.py（照搬 servo-web 的 server.py）。
import { html, Component, useState, useEffect, useRef, useCallback } from './vendor/preact-htm.module.js';
import { Duck3D, JOINT_NAMES } from './duck3d.js';
import { drawServoLabels } from './labels.js';
import { TwoStep } from './confirm.js';
import { Stepper } from './stepper.js';
import { servoReplyStatus } from './startup-status.js';

// 官方参考姿势：microduck_rl scene.xml 的关键帧（servo-web 同一份），弧度、模型约定，按 JOINT_NAMES 顺序。
const POSES = {
  zero: { label: '零位', rad: Array(15).fill(0) },
  stand: { label: '站', rad: [0, -0.0873, -0.4579, -0.0049, 0.453, 0.3491, 0.3491, 0, 0, 0, 0, 0.0873, 0.4579, 0.0049, -0.453] },
  sit: { label: '坐', rad: [0, 0, -0.5236, 1.0472, 0, 0.5, 1.6, 0, 0, 0, 0, 0, 0.5236, -1.0472, 0] },
  fold: { label: '折叠', rad: [0, 0, 1.57, 1.57, 0, 1, 1, 0, 0, 0, 0, 0, -1.57, -1.57, 0] },
};
const IDS = [20, 21, 22, 23, 24, 30, 31, 32, 33, 34, 10, 11, 12, 13, 14];       // = JOINT_NAMES 的顺序
const ID_OF = Object.fromEntries(JOINT_NAMES.map((n, i) => [n, IDS[i]]));
const NAME_OF = Object.fromEntries(IDS.map((id, i) => [id, JOINT_NAMES[i]]));
const GROUP_OF = (id) => (id >= 30 ? 'H' : id >= 20 ? 'L' : 'R');
const GROUPS = [['L', '左腿', '20–24'], ['R', '右腿', '10–14'], ['H', '头颈', '30–34']];
const DANGER = { 5: 'ID：改了会撞号，总线上只能接这一颗再改', 6: '波特率：改了就失联', 8: '应答级别：改成 0 写指令就不回包',
  9: '最小角度限制', 11: '最大角度限制', 19: '卸载条件（保护开关）：关掉过热过流就不自动卸', 33: '运行模式：改成速度模式舵机会一直转' };
const REGS = [[41, '加速度', 1, 'SRAM'], [46, '运行速度', 2, 'SRAM'], [48, '转矩限制', 2, 'SRAM'],
  [50, '位置环P（运行中）', 1, 'SRAM'], [51, '位置环D（运行中）', 1, 'SRAM'], [21, '位置环P', 1, 'EEPROM'],
  [22, '位置环D', 1, 'EEPROM'], [23, '位置环I', 1, 'EEPROM'], [13, '最高温度上限', 1, 'EEPROM'], [19, '卸载条件', 1, 'EEPROM'],
  [28, '保护电流', 2, 'EEPROM'], [9, '最小角度限制', 2, 'EEPROM'], [11, '最大角度限制', 2, 'EEPROM'], [8, '应答级别', 1, 'EEPROM'],
  [33, '运行模式', 1, 'EEPROM'], [5, 'ID', 1, 'EEPROM'], [6, '波特率', 1, 'EEPROM']];

const fmt = (v, d = 0) => (typeof v === 'number' && isFinite(v) ? v.toFixed(d) : '—');
const sign = (v, d = 1) => (typeof v === 'number' ? `${v > 0 ? '+' : ''}${v.toFixed(d)}` : '—');
let calibHandler = null;      // ServoPage 设置：各处的「中位校准」都走同一个预览对话框

// ours ui2 2026-12-08 per Dhruv: the page is laid out as his canvas's "Servos" artboard (English). The servo logic
// (session take-over, ops, drag/nudge/type, calibration preview, tools) is unchanged; ServoStage, Row, ServoList,
// the toolbar (now "Whole duck"), CalibCard and ServoPage's layout were rewritten in place, nothing kept twice.
const TONE = { L: '#338ced', R: '#e76624', H: '#00a888' };          // his group colours: left leg, right leg, head and neck
const GROUPS_UI = [['L', 'Left leg', 'IDs 20 to 24'], ['R', 'Right leg', 'IDs 10 to 14'], ['H', 'Head and neck', 'IDs 30 to 34']];
const fullName = (r) => { const t = String(r?.en || r?.id || ''); return t.charAt(0) + t.slice(1).toLowerCase(); };   // "Left hip yaw"
const shortName = (r) => { const t = fullName(r).replace(/^(left|right) /i, ''); return t.charAt(0).toUpperCase() + t.slice(1); };   // "Hip yaw"
const degText = (v) => (typeof v === 'number' && isFinite(v) ? `${v < 0 ? '\u2212' : '+'}${Math.abs(v).toFixed(1)}°` : '—');

// ---------------- 3D ----------------

const VIEW_LABEL = { live: 'Live', zero: 'Zero position', stand: 'Stand', sit: 'Sit', fold: 'Fold' };
function ServoStage({ sv, pose, setPose, selected, onSelect }) {
  const boxRef = useRef(null), canvasRef = useRef(null), duckRef = useRef(null);
  const [ready, setReady] = useState(false);
  const [moved, setMoved] = useState(false);

  useEffect(() => {
    // ground 'none': his Servos artboard draws a soft drop-shadow under the duck (CSS), no floor
    const d = new Duck3D(canvasRef.current, { view: 'front34', centerX: 0.5, centerY: 0.5, fill: 0.86, ground: 'none' });
    duckRef.current = d;
    d.onUserMove = () => setMoved(true);
    d.onPick = (name) => ID_OF[name] && onSelect(ID_OF[name]);
    d.load('model/').then(() => setReady(true)).catch(() => {});
    return () => d.dispose();
  }, []);

  // 实时：读数换成弧度（方向 ×（读数 − 2048）× 2π / 4096）；参考姿势：官方关键帧
  useEffect(() => {
    const d = duckRef.current;
    if (!d || !ready) return;
    if (pose === 'live') {
      if (sv?.diagnostic) return;   // Raw startup feedback does not establish a calibrated pose.
      if (!sv?.rows?.length) return;
      d.setJoints(sv.rows.map((r) => (Number.isFinite(r.rad) ? r.rad : (r.raw == null ? 0 : r.dir * (r.raw - 2048) * 2 * Math.PI / 4096))));
    } else {
      d.setJoints(POSES[pose].rad);
    }
    d.setGravity(null);
  }, [sv, pose, ready]);

  useEffect(() => {
    if (!ready) return;
    duckRef.current.select(selected ? NAME_OF[selected] : null, selected ? TONE[GROUP_OF(selected)] : null);
  }, [selected, ready]);

  useEffect(() => {
    if (!ready || pose !== 'zero') return undefined;
    return drawServoLabels(duckRef.current, boxRef.current);
  }, [ready, pose]);

  const row = selected ? (sv?.rows || []).find((r) => r.id === selected) : null;
  const line = row ? `${row.id} · ${fullName(row)} · ${degText(row.deg)}` : selected ? `${selected}` : 'None yet';
  return html`<section class="ui2-card ui2-sv-3d" aria-label="3D view">
    <div class="ui2-seg" role="group" aria-label="View">
      ${['live', ...Object.keys(POSES)].map((k) => html`<button type="button" aria-pressed=${pose === k ? 'true' : 'false'}
        onClick=${(e) => { e.currentTarget.blur(); setPose(k); }}>${VIEW_LABEL[k]}</button>`)}
    </div>
    <div class="ui2-sv-stage" ref=${boxRef}>
      <canvas ref=${canvasRef} style=${{ visibility: pose === 'live' && sv?.diagnostic ? 'hidden' : 'visible' }}
        aria-label="Live 3D view of the duck in its current pose" role="img"></canvas>
      ${!ready ? html`<span class="ui2-small ui2-sv-loading">Loading the 3D duck…</span>` : null}
      ${moved ? html`<button type="button" class="ui2-btn ui2-sv-reset" onClick=${(e) => { e.currentTarget.blur(); duckRef.current?.resetView(); setMoved(false); }}>Reset view</button>` : null}
    </div>
    <div class="ui2-sv-selected" aria-live="polite"><span class="ui2-small">Selected servo</span>
      <span class="ui2-sv-selline"><span class="ui2-sv-tone" aria-hidden="true" style=${{ background: row ? TONE[row.group] : 'transparent' }}></span>${line}</span></div>
    <p class="ui2-small">${pose !== 'live' ? 'Reference pose: this is not how the duck stands right now.'
      : sv?.diagnostic ? 'The startup check only has raw readings, so no calibrated pose is shown yet.'
      : 'Drag to rotate the view. Click a servo on the duck, or its row, to select it.'}</p>
  </section>`;
}

// 页头一行「软硬：P5 · D0 · 限力 1000（跟主程序一样 · 来源）」（用户 10-19：上力的 P/D/限力跟主程序一样）。
// 手动在寄存器面板改过、或者有上着力但不一样的，后面标黄说一句。后端 servo_ops.gains_view
function GainsLine({ g }) {
  const man = g.manual || [], off = g.differ_on || [];
  return html`<div class="sv-sub sv-gains" title=${g.detail + (g.warn ? '\n' + g.warn : '')}>
    软硬：P${g.kp} · D${g.kd} · 限力 ${g.limit}（跟主程序一样 · ${g.source}）${
    g.warn ? html` · <span class="sv-warn">参数文件不合法，先按主程序默认（看日志）</span>` : null}${
    man.length ? html` · <span class="sv-warn">手动改过，跟主程序不一样：${man.map((m) => `#${m.id} ${m.what || '寄存器'}=${m.value}（寄存器 ${m.addr}）`).join('、')}</span>`
      : off.length ? html` · <span class="sv-warn">${off.map((i) => '#' + i).join(' ')} 上着力但软硬不一样（先松开再保持就改成这个）</span>` : null}
  </div>`;
}

function Why() {
  return html`<section class="board sv-card sv-why">
    <h3>为什么要人去摆、去标零位</h3>
    <ol>
      <li>每颗舵机里有一个编码器，转一圈是 0–4095 共 4096 格。舵盘是一齿一齿装上去的，每颗装进去的角度都不一样，差一两齿就是好几度。</li>
      <li><b>标定</b>就是照上面这张图，把鸭子摆成官方零位（腿伸直、头摆正、嘴闭上），告诉每颗舵机「你现在这个位置就是 <b>2048</b>」，写进舵机里。</li>
      <li>标好以后，机器读到 2048 就知道这个关节正好在零位。官方程序、训练出来的走路策略、Studio，<b>全部以 2048 为零</b>来算角度。</li>
      <li>没标好的话，策略以为腿是直的，实际弯了几度：走起来会歪、会蹭地、容易摔。</li>
      <li>机器自己不知道零件装成了什么样，只能由人照官方零位摆好，所以这一步要人来做。</li>
    </ol>
  </section>`;
}

// ---------------- 15 颗：同一套列宽，上下对齐 ----------------

function tempClass(r) {
  if (typeof r.temp !== 'number' || typeof r.temp_limit !== 'number' || !r.temp_limit) return '';
  if (r.temp >= r.temp_limit) return 'bad';
  if (r.temp >= r.temp_limit - 10) return 'warn';
  return '';
}

function Row({ r, open, selected, onSelect, op, follow, setHint, motion }) {
  const [drag, setDrag] = useState(null);           // 拖动中的滑块值；松手 0.6 秒后回到实际读数
  const [typed, setTyped] = useState(null);         // 正在输的数字；null = 显示实际读数
  const last = useRef(0), release = useRef(null);
  const name = fullName(r), step = motion?.nudge ?? 1;
  const holdFirst = `${r.id} ${name}: torque is off, so it will not move. Switch it to Hold first.`;
  const send = (v, force) => {
    if (!open) return;
    if (r.torque !== 1) { setHint(holdFirst); return; }
    const now = performance.now();
    if (!force && now - last.current < 50) return;   // 每 50 ms 最多发一次
    last.current = now;
    op({ op: 'goal', id: r.id, pos: v }, 3000, true);
  };
  const onInput = (e) => { const v = +e.target.value; setDrag(v); clearTimeout(release.current); if (follow) send(v, false); };
  const onDone = (e) => { const v = +e.target.value; send(v, true); clearTimeout(release.current); release.current = setTimeout(() => setDrag(null), 600); };
  // 输数字：回车才动（打到一半不动），按「用时」平滑转过去，超出 0–4095 的夹住
  const goTyped = () => {
    const text = typed;
    setTyped(null);
    if (text == null || text.trim() === '' || !isFinite(+text) || !open) return;
    if (r.torque !== 1) { setHint(holdFirst); return; }
    const pos = Math.max(0, Math.min(4095, Math.round(+text)));
    const seconds = motion?.seconds ?? 2;
    setDrag(pos); clearTimeout(release.current); release.current = setTimeout(() => setDrag(null), seconds * 1000 + 600);
    op({ op: 'move', goals: { [r.id]: pos }, seconds, mode: motion?.mode, acc: motion?.acc });
  };
  // 直接写目标会取消平滑过渡，每次须从舵机最新实测位置起步。
  const nudge = (dir) => {
    if (!open) return;
    if (r.torque !== 1) { setHint(holdFirst); return; }
    if (!r.fresh || !Number.isInteger(r.raw)) { setHint(`${r.id} ${name}: waiting for its current position, try again in a moment`); return; }
    const steps = Math.max(1, Math.round(step * 4096 / 360));
    const pos = Math.max(0, Math.min(4095, r.raw + dir * steps));
    setDrag(pos); clearTimeout(release.current); release.current = setTimeout(() => setDrag(null), 1200);
    op({ op: 'goal', id: r.id, pos }, 3000, true);
  };
  const onKey = (e) => {
    if (e.key === 'Enter') { goTyped(); e.target.blur(); }
    else if (e.key === 'Escape') { setTyped(null); e.target.blur(); }
  };
  const val = drag ?? r.raw ?? 2048;
  const c = r.comm || {};
  const reply = servoReplyStatus(r);
  const tone = TONE[r.group];
  return html`<div class=${'ui2-sv-row' + (r.fresh ? '' : ' stale') + (selected ? ' sel' : '')} data-id=${r.id} data-position=${r.fresh ? r.raw : null}>
    <button type="button" class="ui2-sv-pick" aria-pressed=${selected ? 'true' : 'false'} onClick=${() => onSelect(selected ? null : r.id)} title=${name}>
      <span class="ui2-sv-id" style=${{ background: tone }}>${r.id}</span><span class="ui2-sv-short">${shortName(r)}</span></button>
    <input class="ui2-sv-slider" type="range" min="0" max="4095" step="1" value=${val} disabled=${!open} style=${{ accentColor: tone }}
      aria-label=${`${name} position`} onInput=${onInput} onChange=${onDone} />
    <button class="ui2-sv-nudge" type="button" disabled=${!open} aria-label=${`Move ${name} back by ${step}°`} onClick=${() => nudge(-1)}>−</button>
    <input class="ui2-sv-num" type="number" inputmode="numeric" min="0" max="4095" step="1" disabled=${!open}
      value=${typed ?? drag ?? r.raw ?? ''} aria-label=${`${name} target position, 0 to 4095`} title="Type 0 to 4095 and press Enter to move there; Esc cancels"
      onFocus=${(e) => { setTyped(String(drag ?? r.raw ?? '')); e.target.select(); }}
      onInput=${(e) => setTyped(e.target.value)} onKeyDown=${onKey} onBlur=${() => setTyped(null)} />
    <button class="ui2-sv-nudge" type="button" disabled=${!open} aria-label=${`Move ${name} forward by ${step}°`} onClick=${() => nudge(1)}>+</button>
    <span class="ui2-sv-angle">${degText(r.deg)}</span>
    <span class=${'ui2-sv-temp ' + tempClass(r)} title=${r.temp_limit ? `Its temperature limit is ${r.temp_limit} °C` : ''}>${fmt(r.temp)} °C</span>
    <button type="button" class=${'ui2-sv-torque' + (r.torque === 1 ? ' on' : '')} role="switch" aria-checked=${r.torque === 1 ? 'true' : 'false'} disabled=${!open}
      title=${reply ? 'Startup check: only the replies are known, torque state unknown' : r.torque === 1 ? 'Holding: press to let go' : 'Off: press to hold (it lines up with where it is first, so it does not jump)'}
      onClick=${() => op({ op: 'torque', on: r.torque === 1 ? 0 : 1, ids: [r.id] })}>${reply ? reply.word : r.torque === 1 ? 'Hold' : 'Off'}</button>
    <button type="button" class="ui2-sv-center" disabled=${!open} onClick=${() => calibHandler && calibHandler(String(r.id))}
      title="Center calibration: make where it is now the zero position 2048; it holds afterwards">Center</button>
    ${selected ? html`<div class="ui2-sv-more">
      <span>Voltage <b>${fmt(r.volt, 1)} V</b></span><span>Load <b>${fmt(r.load)}</b></span>
      ${r.current_ma != null ? html`<span>Current <b>${fmt(r.current_ma)} mA</b></span>` : null}
      ${r.current_raw != null ? html`<span>Current raw <b>${fmt(r.current_raw)}</b></span>` : null}
      ${r.speed_raw != null ? html`<span>Speed raw <b>${fmt(r.speed_raw)}</b></span>` : null}
      ${r.offset != null ? html`<span title="Register 31: the zero offset stored in the servo">Offset <b>${r.offset}</b></span>` : null}
      ${r.p_run != null ? html`<span title=${`P / D / torque limit while running (RAM 50 / 51 / 48; Studio writes robotd's values before holding, yellow = different). Stored in EEPROM (21 / 22): ${r.p ?? '?'} / ${r.d ?? '?'}`}>P/D/limit <b class=${r.gains_ok === false ? 'warn' : ''}>${r.p_run}/${r.d_run}/${r.limit ?? '?'}</b></span>`
        : r.p != null ? html`<span title="Position loop P / D (registers 21 / 22)">P/D <b>${r.p}/${r.d}</b></span>` : null}
      <span>Bus <b>${reply ? reply.word : `missed ${c.missed ?? 0}${c.asked != null ? ` of ${c.asked}` : ''}`}</b></span>
      ${r.status ? html`<span class="sv-alarm">Status bits ${r.status}</span>` : null}
      <span class="ui2-sv-spacer"></span>
      <span>Direction</span><button type="button" class="ui2-btn ui2-sv-dir" disabled=${!open} onClick=${() => op({ op: 'set_dir', id: r.id, dir: -r.dir })}
        title="Direction ±: press when this servo turns the opposite way to the model. Afterwards write it to robotd (setup step 3) so standing and walking follow. The servo itself is not changed.">${r.dir > 0 ? '+1' : '−1'}</button>
    </div>` : null}
  </div>`;
}

// 舵机数据每秒推 10 次：这一行显示的东西没变就不重画（15 行带滑块，整页重画会让 3D 转起来卡）
const rowSig = (p) => { const r = p.r, c = r.comm || {};
  return [r.raw, r.deg, r.volt, r.temp, r.load, r.current_ma, r.current_raw, r.speed_raw, r.responding, r.torque, r.fresh, r.dir, r.offset, r.p, r.d, r.status,
    r.p_run, r.d_run, r.limit, r.gains_ok, c.missed, c.streak, p.open, p.selected, p.follow,
    p.motion?.seconds, p.motion?.mode, p.motion?.acc, p.motion?.nudge].join('|'); };
class RowPure extends Component {
  shouldComponentUpdate(next) { return rowSig(next) !== rowSig(this.props) || next.op !== this.props.op; }
  render(props) { return html`<${Row} ...${props} />`; }
}

function ServoList({ sv, open, selected, onSelect, op, follow, setHint, motion }) {
  const rows = sv.rows || [];
  return html`<section class="ui2-card ui2-sv-list" aria-label="Servo list">
    <h2 class="ui2-h2">Servo list</h2>
    <div class="ui2-sv-headrow" aria-hidden="true"><span>Servo</span><span>Position (drag)</span><span>Reading</span><span>Angle</span><span>Temp</span><span>Torque</span><span></span></div>
    ${GROUPS_UI.map(([g, label, range]) => {
      const gr = rows.filter((r) => r.group === g);
      const hold = gr.filter((r) => r.torque === 1).length, off = gr.length - hold;
      return html`<div class=${'ui2-sv-group ' + g}>
        <div class="ui2-sv-ghead"><span class="ui2-sv-tone" aria-hidden="true" style=${{ background: TONE[g] }}></span><h3>${label}</h3>
          <span class="ui2-small">${range}</span><span class="ui2-sv-gtorque">${[hold ? `Hold ${hold}` : '', off ? `Off ${off}` : ''].filter(Boolean).join(' · ') || '—'}</span></div>
        ${gr.map((r) => html`<${RowPure} key=${r.id} r=${r} open=${open} selected=${r.id === selected} onSelect=${onSelect}
          op=${op} follow=${follow} setHint=${setHint} motion=${motion} />`)}
      </div>`;
    })}
  </section>`;
}

// ---------------- 常用（3D 下面） ----------------

// 选一颗舵机的下拉框：跟 3D、表格联动（哪边选了，另外两边都跟着变）
function ServoPick({ selected, onSelect, rows, extra }) {
  return html`<select class="ui2-input ui2-sv-pickone" value=${selected ?? ''} onChange=${(e) => onSelect(e.target.value === '' ? null : +e.target.value)}>
    <option value="">Pick a servo</option>
    ${GROUPS_UI.map(([g, label]) => html`<optgroup label=${label}>${(rows || []).filter((r) => r.group === g).map((r) =>
      html`<option value=${r.id}>${r.id} · ${fullName(r)}</option>`)}</optgroup>`)}
    ${extra?.length ? html`<optgroup label="Other IDs found">${extra.map((f) =>
      html`<option value=${f.id}>${f.id} · ${f.kind === 'imu' ? 'IMU board' : 'not numbered yet'}</option>`)}</optgroup>` : null}
  </select>`;
}

// "Whole duck" (his canvas; was the toolbar): torque for all, stop, poses and tools, how moves are sent, follow drag.
function WholeDuck({ open, op, link, motion, setMotion, idle, setIdle, follow, setFollow, poses, setHint, syncSliders, note }) {
  const ms = { seconds: motion.seconds, mode: motion.mode, acc: motion.acc };
  // 存的姿态里名字带这个词的（实机调好的）优先；站姿没有就用官方站姿
  // ours 2026-12-08 per Dhruv: English names work too ("stand ...", "tuck ...") since the page is in English
  const ALIASES = { '站姿': ['stand'], '缩起来': ['tuck'] };
  const named = (word) => poses.find((p) => p.name.includes(word) || (ALIASES[word] || []).some((a) => p.name.toLowerCase().includes(a)));
  const goNamed = (word, fallbackKey, en) => {
    const p = named(word);
    if (p) op({ op: 'go_pose', file: p.file, ...ms });
    else if (fallbackKey) op({ op: 'official', key: fallbackKey, ...ms });
    else setHint(`No pose called "${en}" yet: pose the duck, then save one named "${en}" under More → Saved poses`);
  };
  const stepper = (label, value, unit, min, max, stepBy, set, less, more) => html`<div class="ui2-sv-stepper" role="group" aria-label=${label}>
    <span>${label}</span>
    <button type="button" class="ui2-btn" aria-label=${less} disabled=${value <= min} onClick=${() => set(Math.max(min, +(value - stepBy).toFixed(2)))}>−</button>
    <span class="ui2-sv-stepval">${value}${unit}</span>
    <button type="button" class="ui2-btn" aria-label=${more} disabled=${value >= max} onClick=${() => set(Math.min(max, +(value + stepBy).toFixed(2)))}>+</button></div>`;
  return html`<section class="ui2-card ui2-sv-whole" aria-label="Whole duck">
    <div class="ui2-card-head"><h2 class="ui2-h2">Whole duck</h2><span class="ui2-small" aria-live="polite">${note || ''}</span></div>
    <div class="ui2-acts">
      <button type="button" class="ui2-btn strong" disabled=${!open} onClick=${() => op({ op: 'torque', on: 1 })} title="Each servo lines up with where it is first, so nothing jumps">All torque on</button>
      <button type="button" class="ui2-btn danger-line" disabled=${!open} onClick=${(e) => { e.currentTarget.blur(); link.cmd('relax', {}, 7000); }}
        title="This page's emergency stop (Space works too): all 15 go limp and it reads back to confirm. Nothing turns torque back on by itself.">All torque off</button>
      <button type="button" class="ui2-btn danger-line" disabled=${!open} onClick=${() => op({ op: 'stop' })} title="Stop any move or lively mode right where it is">Stop</button>
    </div>
    <h3 class="ui2-h3">Poses and tools</h3>
    <div class="ui2-acts">
      <button type="button" class="ui2-btn" disabled=${!open} onClick=${() => op({ op: 'official', key: 'zero', ...ms })}
        title="Zero position = legs straight, feet flat, head level, mouth closed: officially every servo reads 2048 here">All to zero position (2048)</button>
      <button type="button" class="ui2-btn" disabled=${!open} onClick=${() => goNamed('站姿', 'stand', 'stand')}
        title="Your saved pose with stand in its name if there is one, otherwise the official standing pose">Standing pose</button>
      <button type="button" class="ui2-btn" disabled=${!open} onClick=${() => goNamed('缩起来', null, 'tuck')} title="Your saved pose with tuck in its name">Tuck</button>
      <button type="button" class="ui2-btn" disabled=${!open} onClick=${syncSliders}>Align sliders</button>
      <button type="button" class="ui2-btn" disabled=${!open} onClick=${async () => { const r = await op({ op: 'idle', on: !idle }); if (r.ok) setIdle(!idle); }}
        title="Small random head moves: tilt, shake, nod, open the mouth, look around. Only servos 30 to 34.">${idle ? 'Stop lively mode' : 'Lively mode'}</button>
      <button type="button" class="ui2-btn" disabled=${!open} onClick=${() => op({ op: 'scan', ids: '20-24,30-34,10-14' })}>Scan again</button>
    </div>
    <h3 class="ui2-h3">How moves are sent</h3>
    <div class="ui2-sv-steppers">
      ${stepper('Duration', motion.seconds, ' s', 0, 30, 0.5, (v) => setMotion({ ...motion, seconds: v }), 'Shorter duration', 'Longer duration')}
      ${stepper('Per click', motion.nudge, '°', 0.5, 10, 0.5, (v) => setMotion({ ...motion, nudge: v }), 'Smaller step', 'Larger step')}
    </div>
    <button type="button" class="ui2-switch" role="switch" aria-checked=${follow ? 'true' : 'false'} onClick=${() => setFollow(!follow)}
      title="On: a servo follows the slider while you drag. Off: it moves when you let go."><span class="track" aria-hidden="true"></span>Follow drag ${follow ? 'on' : 'off'}</button>
  </section>`;
}

// "More" (his canvas): opens the folded tools at the bottom of the page, at the right part.
function MoreLinks({ show }) {
  const go = (id) => (e) => { e.preventDefault(); show(id); };
  return html`<section class="ui2-card" aria-label="More tools">
    <h2 class="ui2-h2">More</h2>
    <div class="ui2-sv-links">
      <a href="#/servos" onClick=${go('sv-more-numbering')}>New servo ID</a>
      <a href="#/servos" onClick=${go('sv-more-motion')}>Motion style</a>
      <a href="#/servos" onClick=${go('sv-more-poses')}>Saved poses</a>
      <a href="#/servos" onClick=${go('sv-more-tools')}>Advanced tools</a>
      <a href="#/logs">Logs</a>
    </div>
  </section>`;
}

function CalibCard({ open, op, selected, onSelect, rows }) {
  const [ids, setIds] = useState('20-24,30-34,10-14');
  return html`<section class="ui2-card ui2-sv-calib" aria-label="Center calibration">
    <h2 class="ui2-h2">Center calibration</h2>
    <div class="ui2-sv-line">
      <label class="ui2-field">Center one <${ServoPick} selected=${selected} onSelect=${onSelect} rows=${rows} /></label>
      <button type="button" class=${'ui2-btn' + (open && selected ? ' primary' : '')} disabled=${!open || !selected}
        onClick=${() => calibHandler && calibHandler(String(selected))}>Center-calibrate this one</button>
      <span class="ui2-small">Or press Center on any row.</span>
    </div>
    <div class="ui2-sv-line">
      <label class="ui2-field">Batch <input type="text" class="ui2-input ui2-sv-ids" value=${ids} onInput=${(e) => setIds(e.target.value)} title="Which servos to calibrate" /></label>
      <button type="button" class="ui2-btn strong" disabled=${!open} onClick=${() => calibHandler && calibHandler(ids)}>Batch calibrate</button>
      <button type="button" class="ui2-btn" disabled=${!open} onClick=${() => { if (window.confirm('Undo the last calibration: write back the offsets saved before it?')) op({ op: 'undo' }, 30000); }}>Undo last</button>
    </div>
    <p class="ui2-small">Pose the duck in the official zero position (legs straight, head straight, mouth closed), then calibrate: the current position becomes 2048. A preview comes first and nothing is written until you confirm. Afterwards the servos hold automatically.</p>
  </section>`;
}

// ---------------- 更多（折叠） ----------------

function MoreArea({ open, op, motion, setMotion, follow, setFollow, poses, setPoses, selected, onSelect, sv, dirs, link, detailsRef }) {
  const [name, setName] = useState('');
  const ms = { seconds: motion.seconds, mode: motion.mode, acc: motion.acc };
  return html`<details class="ui2-card ui2-sv-morearea" ref=${detailsRef} id="ui2-sv-more">
    <summary>More tools: new servo ID, motion style, saved poses, advanced tools, log</summary>
    <div class="sv-more-grid">
      <section class="sv-form" id="sv-more-motion">
        <span class="sv-label">官方姿势</span>
        <div class="sv-ctrl">
          ${Object.entries(POSES).map(([k, p]) => html`<button class="btn-light" disabled=${!open} onClick=${() => {
            if (k === 'fold' && !window.confirm('去折叠：膝只折 88°（官方 90° 会顶到零件）。零点没校准的话别用：膝差几度就顶上零件了。继续？')) return;
            op({ op: 'official', key: k, ...ms });
          }}>去${p.label}</button>`)}
        </div>
        <span class="sv-label">运动方式</span>
        <div class="sv-ctrl"><select value=${motion.mode} onChange=${(e) => setMotion({ ...motion, mode: e.target.value })}>
          <option value="profile">平滑（舵机自己走梯形曲线）</option><option value="stream">流式（这边一步步发）</option></select>
          <span class="sv-inline">加速度 <${Stepper} value=${motion.acc} min=${1} max=${254}
            onChange=${(v) => setMotion({ ...motion, acc: v === '' ? 0 : v })} aria-label="加速度" /></span></div>
        <span class="sv-label" id="sv-more-poses">存的姿态</span>
        <div class="sv-ctrl sv-chips">
          ${poses.length ? poses.map((p) => html`<span class="sv-chip"><button disabled=${!open} onClick=${() => op({ op: 'go_pose', file: p.file, ...ms })} title=${p.time}>${p.name}</button>
            <button class="x" disabled=${!open} title="删除（挪进回收站，能找回）" onClick=${async () => { if (!window.confirm(`删除姿态「${p.name}」？`)) return; const r = await op({ op: 'delete_pose', file: p.file }); if (r.ok) setPoses(r.data.poses); }}>×</button></span>`)
            : html`<span class="sv-small">还没有</span>`}
        </div>
        <span></span>
        <div class="sv-ctrl"><input type="text" placeholder="名字，比如 缩起来" value=${name} onInput=${(e) => setName(e.target.value)} />
          <button class="btn-light" disabled=${!open || !name.trim()} onClick=${async () => { const r = await op({ op: 'save_pose', name }); if (r.ok) { setPoses(r.data.poses); setName(''); } }}>存当前位置</button></div>
      </section>
      <${Tools} open=${open} op=${op} selected=${selected} onSelect=${onSelect} sv=${sv} dirs=${dirs} />
    </div>
    <${LogBox} link=${link} />
  </details>`;
}

// 新舵机编号：主板烧完镜像就能当调试板用（用户 11-17）。出厂都是 1 号，一起接会撞号，所以一次只接一颗新的：
// 找舵机 → 选它要装的位置 → 写 ID → 换下一颗。
function Numbering({ open, op, rows, found, setFound, missing, setMissing }) {
  const [from, setFrom] = useState('');
  const [to, setTo] = useState('');
  const [note, setNote] = useState(null);
  const cn = Object.fromEntries((rows || []).map((r) => [r.id, r.cn]));
  const fresh = (found || []).filter((f) => f.kind === 'servo' && !f.known);
  const find = async (keepNote) => {
    const r = await op({ op: 'find' }, 40000);
    if (!r.ok || !r.data) return null;
    const list = r.data.found, lack = r.data.missing;
    setFound(list); setMissing(lack);
    const first = list.find((f) => f.kind === 'servo' && !f.known);
    setFrom(first ? String(first.id) : ''); setTo(lack.length ? String(lack[0]) : '');
    if (!keepNote) setNote(null);
    return r.data;
  };
  const write = async () => {
    const a = +from, b = +to;
    if (!window.confirm(`把 ${a} 号改成 ${b} 号（${cn[b] || '自定义'}）？改的时候总线上只能有一颗 ${a} 号。`)) return;
    const r = await op({ op: 'set_id', old: a, new: b }, 10000);
    if (!r.ok) return;
    const ok = r.data?.ok;
    const after = await find(true);
    const left = after ? after.missing : [];
    setNote(ok ? `这颗现在是 ${b} 号${cn[b] ? ` · ${cn[b]}` : ''}。${left.length ? `还差 ${left.length} 颗（${left.join('、')}）：断电换下一颗，再点「找舵机」。` : '15 个位置都齐了。'}`
      : `写了，但 ${b} 号 ping 不通：再点一次「找舵机」看它现在是几号。`);
  };
  return html`<section class="sv-form sv-numbering" id="sv-more-numbering">
    <span class="sv-label">新舵机编号</span>
    <div class="sv-ctrl">
      <button class="btn-dark sv-find" disabled=${!open} onClick=${() => find(false)}>找舵机</button>
      <span class="sv-small">新舵机出厂都是 1 号，一起接会撞号：一次只接一颗新的，编好再换下一颗。</span>
    </div>
    ${found ? html`<span class="sv-label">找到</span>
    <div class="sv-ctrl sv-chips sv-found">
      ${found.length ? found.map((f) => html`<span class=${'sv-chip' + (f.kind === 'servo' && !f.known ? ' new' : '')} data-id=${f.id}>
        ${f.id} · ${f.kind === 'imu' ? 'IMU 小板' : f.known ? (cn[f.id] || f.joint) : '还没编号'}</span>`)
        : html`<span class="sv-small">一颗都没找到：看看舵机线和电池接好没有。</span>`}
    </div>
    ${fresh.length > 1 ? html`<span></span><p class="sv-warn">有 ${fresh.length} 颗还没编号的。编号相同的两颗会一起被改，先确认它们编号各不相同。</p>` : null}
    <span class="sv-label">编成</span>
    <div class="sv-ctrl">
      <select class="sv-from" value=${from} onChange=${(e) => setFrom(e.target.value)}>
        <option value="">选要改的那颗</option>
        ${found.filter((f) => f.kind === 'servo').map((f) => html`<option value=${f.id}>${f.id} · ${f.known ? (cn[f.id] || f.joint) : '还没编号'}</option>`)}
      </select>
      <span>→</span>
      <select class="sv-to" value=${to} onChange=${(e) => setTo(e.target.value)}>
        <option value="">选它要装的位置</option>
        ${GROUPS.map(([g, label]) => html`<optgroup label=${label}>${(rows || []).filter((r) => r.group === g).map((r) =>
          html`<option value=${r.id} disabled=${!missing.includes(r.id)}>${r.id} · ${r.cn}${missing.includes(r.id) ? '' : '（已有）'}</option>`)}</optgroup>`)}
      </select>
      <button class="btn-danger sv-write-id" disabled=${!open || from === '' || to === '' || from === to} onClick=${write}>写 ID</button>
    </div>` : null}
    ${note ? html`<span></span><p class="sv-out sv-number-note">${note}</p>` : null}
  </section>`;
}

function Tools({ open, op, selected, onSelect, sv, dirs }) {
  const [found, setFound] = useState(null);         // 「找舵机」的结果：不在 15 个编号里的也能在下面选
  const [missing, setMissing] = useState([]);
  const [other, setOther] = useState(null);         // 选中的是 15 个编号以外的那颗
  const extra = (found || []).filter((f) => !f.known);
  const sel = other ?? selected ?? 20;
  const pick = (id) => { if (extra.some((f) => f.id === id)) setOther(id); else { setOther(null); onSelect(id ?? 20); } };
  const [newId, setNewId] = useState('');
  const [reg, setReg] = useState(41);
  const [size, setSize] = useState(1);
  const [val, setVal] = useState('');
  const [unlock, setUnlock] = useState(false);
  const [scanIds, setScanIds] = useState('20-24,30-34,10-14');
  const [out, setOut] = useState(null);
  const online = new Set((sv.rows || []).filter((r) => r.fresh).map((r) => r.id));
  const run = async (args, t) => { const r = await op(args, t); if (r.ok && r.data) setOut({ op: args.op, ...r.data }); };
  const copyDirs = () => {
    const line = 'directions = [' + IDS.map((id) => ((dirs[id] ?? -1) < 0 ? -1 : 1)).join(', ') + ']';
    navigator.clipboard?.writeText(line);
    setOut({ op: 'note', text: `已复制：${line}（robotd.toml 的 [bus.feetech] directions，顺序 20–24、30–34、10–14）` });
  };
  return html`<${Numbering} open=${open} op=${op} rows=${sv.rows} found=${found} setFound=${setFound} missing=${missing} setMissing=${setMissing} />
  <section class="sv-form" id="sv-more-tools">
    <span class="sv-label">舵机</span>
    <div class="sv-ctrl"><${ServoPick} selected=${sel} onSelect=${pick} rows=${sv.rows} extra=${extra} /></div>
    <span class="sv-label">高级</span>
    <div class="sv-ctrl">
      <button class="btn-light" disabled=${!open} onClick=${() => run({ op: 'dump', id: sel })}>导出寄存器</button>
      <button class="btn-light" disabled=${!open} onClick=${() => { if (window.confirm(`重启 ${sel}（先关扭矩，约 0.8 秒后回来）？`)) run({ op: 'reboot', id: sel }); }}>重启</button>
      <button class="btn-light" onClick=${copyDirs}>复制 robotd 方向表</button>
    </div>
    <span class="sv-label">改 ID</span>
    <div class="sv-ctrl"><span>${sel} →</span>
      <select value=${newId} onChange=${(e) => setNewId(e.target.value)}>
        <option value="">选新 ID</option>
        ${Array.from({ length: 254 }, (_, i) => i).filter((i) => i !== sel).map((i) => html`<option value=${i}>${i}${online.has(i) ? '（已占用）' : ''}</option>`)}
      </select>
      <button class="btn-danger" disabled=${!open || newId === ''} onClick=${() => {
        if (online.has(+newId)) { window.alert(`ID ${newId} 已经有舵机在用，会撞号`); return; }
        if (window.confirm(`把 ${sel} 改成 ${newId}？改的时候总线上最好只接这一颗。`)) run({ op: 'set_id', old: sel, new: +newId });
      }}>写 ID</button></div>
    <span class="sv-label">写寄存器</span>
    <div class="sv-ctrl"><select value=${reg} onChange=${(e) => { const r = REGS.find((x) => x[0] === +e.target.value); setReg(+e.target.value); setSize(r ? r[2] : 1); setUnlock(r ? r[3] === 'EEPROM' : false); }}>
        ${REGS.map(([a, n, s, area]) => html`<option value=${a}>${a} · ${n}（${s} 字节 ${area}）</option>`)}</select>
      <input type="number" value=${val} onInput=${(e) => setVal(e.target.value)} placeholder="值" style="width:80px" />
      <label class="sv-inline"><input type="checkbox" checked=${unlock} onChange=${(e) => setUnlock(e.target.checked)} /> 解锁写</label>
      <button class=${DANGER[reg] ? 'btn-danger' : 'btn-light'} disabled=${!open || val === ''} onClick=${() => {
        if (DANGER[reg] && !window.confirm(`危险：${DANGER[reg]}\n确定把 ${sel} 的寄存器 ${reg} 写成 ${val}？`)) return;
        run({ op: 'write_reg', id: sel, addr: +reg, size, value: +val, unlock });
      }}>写</button></div>
    ${DANGER[reg] ? html`<span></span><p class="sv-warn">寄存器 ${reg}：${DANGER[reg]}</p>` : null}
    <span class="sv-label">总线</span>
    <div class="sv-ctrl">
      <button class="btn-light" disabled=${!open} onClick=${() => run({ op: 'timing', n: 200 }, 30000)}>时序测试 ×200</button>
      <button class="btn-light" disabled=${!open} onClick=${() => run({ op: 'scan_all' }, 30000)}>全网扫描 0–253</button>
      <input type="text" value=${scanIds} onInput=${(e) => setScanIds(e.target.value)} style="width:140px" />
      <button class="btn-light" disabled=${!open} onClick=${() => run({ op: 'scan', ids: scanIds })}>扫描</button>
    </div>
    ${out ? html`<span></span><${ToolOut} out=${out} />` : null}
  </section>`;
}

function ToolOut({ out }) {
  if (out.op === 'note') return html`<p class="sv-small">${out.text}</p>`;
  if (out.op === 'timing') return html`<p class="sv-out num">时序：${out.n} 次 × ${out.ids} 颗 · 最快 ${out.min_ms} ms · 平均 ${out.avg_ms} ms · p99 ${out.p99_ms} ms · 最慢 ${out.max_ms} ms · 漏读 ${out.fails}</p>`;
  if (out.op === 'scan' || out.op === 'scan_all') return html`<p class="sv-out">在线 ${out.found.length} 颗：${out.found.join('、') || '无'}${out.lost?.length ? `；不在线：${out.lost.join('、')}` : ''}</p>`;
  if (out.op === 'set_id') return html`<p class="sv-out">${out.ok ? '改好了，新 ID ping 得通' : '新 ID ping 不通'}</p>`;
  if (out.op === 'write_reg') return html`<p class="sv-out">原来 ${out.old} → 读回 ${out.new}${out.same ? ' ✓' : '（读回跟写的不一样）'}</p>`;
  if (out.op === 'dump') {
    const md = ['| 地址 | 名称 | 区 | 值 |', '|---|---|---|---|', ...out.rows.map((r) => `| ${r.addr} | ${r.name} | ${r.area} | ${r.value} |`)].join('\n');
    const download = () => {
      const a = document.createElement('a');
      a.href = URL.createObjectURL(new Blob([JSON.stringify(out, null, 1)], { type: 'application/json' }));
      a.download = `HD-1910-id${out.id}-regs-${new Date().toISOString().slice(0, 10)}.json`; a.click();
    };
    return html`<div class="sv-out">
      <div class="sv-ctrl"><b>#${out.id} 寄存器</b><button class="btn-light" onClick=${download}>下载 JSON</button>
        <button class="btn-light" onClick=${() => navigator.clipboard?.writeText(md)}>复制 Markdown 表</button></div>
      <div class="sv-dump">${out.rows.map((r) => html`<span class=${DANGER[r.addr] ? 'danger' : ''}><i>${r.addr}</i> ${r.name} <b class="num">${r.value}</b></span>`)}</div>
    </div>`;
  }
  return null;
}

function LogBox({ link }) {
  const [items, setItems] = useState([]);
  useEffect(() => link.on((m) => {
    if (m.t === 'log' && ['总线', '校准', '安全', '命令'].includes(m.entry.cat)) setItems((xs) => [m.entry, ...xs].slice(0, 60));
  }), []);
  return html`<div class="sv-logwrap">
    <div class="sv-label">日志 <span class="sv-small">（总线、校准、安全；全部在左边「日志」页）</span></div>
    <div class="sv-log">${items.length ? items.map((e) => html`<div key=${e.n} class=${e.level}><span class="num">${e.t}</span> [${e.cat}] ${e.msg}${e.raw ? html` <small>${e.raw}</small>` : null}</div>`)
      : html`<span class="sv-small">还没有</span>`}</div>
  </div>`;
}

function CalibDialog({ plan, onOk, onCancel }) {
  const big = plan.rows.filter((r) => r.diff_deg != null && Math.abs(r.diff_deg) > plan.big_deg);
  return html`<div class="sv-modal" role="dialog" aria-modal="true">
    <div class="board sv-modal-box">
      <h2>中位校准（官方零位 2048）</h2>
      <p class="sv-small">鸭子要摆成官方零位：腿伸直、头摆正、嘴闭上。每颗只关几毫秒扭矩；校完自动保持住。${plan.sim ? '（演示：没接舵机，校的是假的）' : ''}</p>
      <table class="sv-plan"><thead><tr><th>舵机</th><th class="r">现在</th><th class="r">写成</th><th class="r">差</th></tr></thead>
        <tbody>${plan.rows.map((r) => html`<tr class=${big.includes(r) ? 'big' : ''}><td>${r.id}</td><td class="r num">${fmt(r.pos)}</td>
          <td class="r num">2048</td><td class="r num">${r.diff_deg == null ? '读不到' : sign(r.diff_deg) + '°'}</td></tr>`)}</tbody></table>
      ${big.length ? html`<p class="sv-warn">有 ${big.length} 颗差 ${plan.big_deg}° 以上。装舵盘时转了半圈没关系；要是方向 ± 设反了，校进去的零点是错的。</p>` : null}
      <div class="sv-modal-btns"><button class="btn-light" onClick=${onCancel}>取消</button>
        <button class="btn-dark" onClick=${() => { if (!big.length || window.confirm(`有 ${big.length} 颗差 ${plan.big_deg}° 以上，确定照现在的位置校？`)) onOk(); }}>确认，校准 ${plan.rows.length} 颗</button></div>
    </div>
  </div>`;
}

// ---------------- 页面 ----------------

// 「交还主程序」：页面内两步确认（confirm.js 的 TwoStep，跟测急停的跳过共用：审查 D4）——第一下旁边冒出确认按钮，
// 700 ms 后、3 秒内点它才交还（舵机页头上、每一页顶上的提示条都用它）。
// 交还走后端 hand_back：先等在路上的舵机操作做完，再在总线上全部卸力并回读确认、关总线、起主程序（小助手在的话）。
// 交还是 Studio 当场卸力（审查 D7：以前写「主程序起来时会松开」不对；不卸力的交接要等 fork 的 robotd 部署）
const HANDBACK_ASK = '交还：马上把 15 颗全部松开，鸭子会软下来——先扶住或放平';
export function HandBackButton({ link, label = '交还主程序', ask = HANDBACK_ASK, cls }) {
  const [err, setErr] = useState(null);
  const confirm = async () => {
    setErr(null);
    const r = await link.cmd('servo.close', {}, 90000);     // 小助手起主程序要等启动四步（最多 60 秒）
    if (!r.ok) setErr(r.reason || r.error || '没交还成');
  };
  return html`<span class="sv-handback"><${TwoStep} label=${label} ask=${ask} cls=${cls} busyLabel=${label === '交还主程序' ? '交还中…' : 'Disconnecting…'} onConfirm=${confirm} />${
    err ? html`<span class="sv-warn">${err}</span>` : null}</span>`;
}

export function ServoPage({ sv, link, leaveGuards }) {
  const [pose, setPose] = useState('live');
  const [selected, setSelected] = useState(null);
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState(null);
  const [hint, setHint] = useState(null);
  const [motion, setMotion] = useState({ seconds: 2, mode: 'profile', acc: 30, nudge: 1 });
  const [follow, setFollow] = useState(true);
  const [poses, setPoses] = useState([]);
  const [idle, setIdle] = useState(false);
  const [plan, setPlan] = useState(null);
  const [syncKey, setSyncKey] = useState(0);
  const open = sv?.state === 'open';
  // 滑块对齐当前位置：重建表格，所有滑块丢掉拖动中的值、回到实际读数（平时松手 0.6 秒也会自己回去）
  const syncSliders = useCallback(() => { setSyncKey((k) => k + 1); setHint('Sliders aligned with where the servos are'); }, []);
  const dirs = Object.fromEntries((sv?.rows || []).map((r) => [r.id, r.dir]));

  // 这几个函数要固定不变（useCallback）：每行按「数据变没变」决定重不重画，函数一变就白比了
  const onSelect = useCallback((id) => setSelected(id), []);
  // 舵机操作：不成就在页头显示原因；quiet = 滑块这种高频的，成功了不打扰
  const op = useCallback(async (args, timeout = 15000, quiet = false) => {
    const r = await link.cmd('servo.op', args, timeout);
    if (!r.ok) setMsg(r.reason || r.error || '没成功');
    else if (!quiet) setMsg(null);
    return r;
  }, []);
  const run = async (name, args = {}) => {
    setBusy(true); setMsg(null);
    const r = await link.cmd(name, args, 15000);
    setBusy(false);
    if (!r.ok) setMsg(r.reason || r.error || '没成功');
  };
  // 用户 10-18：「点开舵机页自然就接进来了」——进来自动接管。离开：后来又定了「舵机这个页面出去的时候应该保持住使能，
  // 不应该泄力」——有舵机保持着就不交还（fork 的 robotd 一起来就先全部卸力：duck-control feetech.rs:1495），会话留着、
  // 每一页顶上有提示条；没有舵机保持着才自动交还。要交还点「交还主程序」（两步确认）
  const [ports, setPorts] = useState(null);       // {ports, port, sim}：电脑上插 USB 转 TTL 时选串口（跟 servo-web 一样）
  const [pick, setPick] = useState('');
  const loadPorts = async () => {
    const r = await link.cmd('servo.ports', {}, 5000);
    if (r.ok) { setPorts(r.data); setPick((p) => p || (r.data.sim ? 'sim' : r.data.port || '')); }
    return r.ok ? r.data : null;
  };
  useEffect(() => {
    // 配好了串口（鸭子上是 /dev/ttyS2）或者模拟：进来直接接管；电脑上没配：等人选好串口点「连接」
    let alive = true;
    link.whenOpen().then(() => loadPorts()).then((d) => { if (alive && d && (d.port || d.sim)) run('servo.open'); });
    // 离开：后端看现在有没有舵机保持着（页面上的数可能旧了），有就不交还，没有才交还。不再弹「确定离开？」
    return () => { alive = false; link.cmd('servo.close', { if_idle: true }, 15000); };
  }, []);
  calibHandler = useCallback(async (ids) => {
    const text = Array.isArray(ids) ? ids.join(',') : String(ids);
    const r = await op({ op: 'calib_plan', ids: text });
    if (r.ok) setPlan({ ...r.data, ids: text });
  }, []);
  useEffect(() => { if (open) op({ op: 'poses' }).then((r) => r.ok && setPoses(r.data.poses)); else setIdle(false); }, [open]);
  useEffect(() => { if (!hint) return undefined; const t = setTimeout(() => setHint(null), 4000); return () => clearTimeout(t); }, [hint]);

  const dr = sv?.drop_rate;
  // ours ui2 2026-12-08 per Dhruv: his "Servos" artboard. Head with stats, the connection strip, then 3D + whole duck +
  // more on the left and center calibration + servo list on the right; the folded tools and the calibration preview
  // stay at the bottom as before.
  const moreRef = useRef(null);
  const showMore = (id) => {
    const d = moreRef.current; if (!d) return;
    d.open = true;
    requestAnimationFrame(() => (document.getElementById(id) || d).scrollIntoView({ behavior: 'smooth', block: 'center' }));
  };
  const stat = (label, value) => html`<div class="ui2-sv-stat"><span>${label}</span><b>${value}</b></div>`;
  return html`<div class="ui2-page ui2-sv-page" data-ours-theme="keep">
    <div class="ui2-page-head">
      <div><h1 class="ui2-h1">Servos</h1><p>Read, move and center the 15 servos.</p></div>
      <div class="ui2-sv-stats">
        ${stat('Online', `${sv?.online ?? '—'} / ${sv?.total ?? 15}`)}
        ${stat('Avg voltage', `${fmt(sv?.avg_volts, 1)} V`)}
        ${stat('Refresh', `${open ? fmt(sv?.hz, 0) : '—'} Hz`)}
        ${stat('Frame loss', `${open && dr != null ? (dr * 100).toFixed(1) : '—'} %`)}
        ${stat('Hold', `${sv?.holding ?? '—'}`)}
      </div>
    </div>
    ${msg || sv?.error ? html`<section class="ui2-banner bad" role="alert"><div><b>${msg || "Can't open the servo bus"}</b>${msg ? null : html`<span>${sv?.error || ''}</span>`}</div>
      <button type="button" class="ui2-btn" onClick=${() => setMsg(null)}>Got it</button></section>` : null}
    ${sv?.marker_error ? html`<section class="ui2-banner" role="status"><div><b>The session marker was not written</b><span>${sv.marker_error}</span></div></section>` : null}
    <section class=${'ui2-sv-conn' + (open ? ' on' : '')} aria-label="Connection">
      <div class="ui2-sv-connline">${open
        ? html`<b>Taken over: you can move the servos</b><span>Moves go out as you drag, nudge or center. ${sv.port} · robotd is paused, so the gamepad is off${sv.latched ? ' · all servos are limp' : ''}. Leaving this page keeps them holding; Disconnect hands them back.</span>`
        : busy ? html`<b>Taking over the servo bus…</b><span>robotd pauses while you adjust the servos.</span>`
        : html`<b>Not taken over · read-only</b><span>Pick a serial port and connect to move, center or change torque.${sv?.diagnostic ? ' robotd is in its startup check, so these are raw readings.' : ''}</span>`}</div>
      <label class="ui2-field">Serial port
        <select class="ui2-input ui2-sv-port" value=${pick} onFocus=${loadPorts} onChange=${(e) => setPick(e.target.value)} disabled=${open}
          title=${open ? 'Disconnect first to change the serial port' : ''}>
          <option value="">Pick serial port…</option>
          ${(ports?.ports || []).map((p) => html`<option value=${p.device}>${p.device}${p.desc ? ` · ${p.desc}` : ''}</option>`)}
          ${ports?.port && !(ports.ports || []).some((p) => p.device === ports.port) ? html`<option value=${ports.port}>${ports.port}</option>` : null}
          <option value="sim">Demo (no servos, just look at the page)</option>
        </select></label>
      ${open ? html`<${HandBackButton} link=${link} label="Disconnect" cls="ui2-btn"
          ask="Disconnect now: all 15 servos go limp and the duck slumps. Hold it or lay it down first." />`
        : html`<button type="button" class=${'ui2-btn' + (pick && !busy ? ' primary' : '')} disabled=${busy || !pick} onClick=${() => run('servo.open', { port: pick })}>Connect</button>`}
    </section>
    ${open && sv.gains ? html`<${GainsLine} g=${sv.gains} />` : null}
    <div class="ui2-cols">
      <div class="ui2-col-side ui2-sv-left">
        <${ServoStage} sv=${sv} pose=${pose} setPose=${setPose} selected=${selected} onSelect=${onSelect} />
        ${pose === 'zero' ? html`<${Why} />` : null}
        <${WholeDuck} open=${open} op=${op} link=${link} motion=${motion} setMotion=${setMotion} idle=${idle} setIdle=${setIdle}
          follow=${follow} setFollow=${setFollow} poses=${poses} setHint=${setHint} syncSliders=${syncSliders} note=${hint} />
        <${MoreLinks} show=${showMore} />
      </div>
      <div class="ui2-col-main ui2-sv-right">
        <${CalibCard} open=${open} op=${op} selected=${selected} onSelect=${onSelect} rows=${sv?.rows} />
        <${ServoList} key=${'list' + syncKey} sv=${sv || { rows: [] }} open=${open} selected=${selected} onSelect=${onSelect} op=${op} follow=${follow} setHint=${setHint} motion=${motion} />
      </div>
    </div>
    <${MoreArea} open=${open} op=${op} motion=${motion} setMotion=${setMotion} follow=${follow} setFollow=${setFollow} detailsRef=${moreRef}
      poses=${poses} setPoses=${setPoses} selected=${selected} onSelect=${onSelect} sv=${sv || { rows: [] }} dirs=${dirs} link=${link} />
    ${plan ? html`<${CalibDialog} plan=${plan} onCancel=${() => setPlan(null)} onOk=${async () => {
      const ids = plan.ids; setPlan(null);
      const r = await op({ op: 'calibrate', ids }, 60000);
      if (r.ok) {
        const d = r.data, bad = Object.keys(d.bad || {});
        setHint(`Calibrated: ${d.ok.length} OK${bad.length ? `, failed ${bad.join(', ')} (see Logs)` : ''}; the good ones now hold`);
      }
    }} />` : null}
  </div>`;
}
