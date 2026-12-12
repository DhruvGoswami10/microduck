// 舞台上的 3D 鸭子。模型就是 servo-web 的 model/（官方 CAD 导出，见 model/NOTICE.md）。
//
// 规矩（review-design-v3 V2、V7）：
// - 表达「现在」：关节角来自状态流，机身按 IMU 的重力方向倾斜；不自转。
// - 能拖着转，转到哪停在哪（用户 10-18：不要自己弹回去）；点「回正」才回默认机位。
// - 点一下舵机就选中它（点击选中、加深，不需要放大）：
//   模型里 15 个 xl330 零件就是 15 颗舵机的外壳。先使用模型的明确绑定，其余按距离一一配上；
//   点到的不是舵机（腿、壳），就选带动这个零件的那颗。按下到松开挪了 6 像素以上算拖动，不算点。
// - 只在有变化时重画：模型 40 多万面，一直按 60 帧画会把笔记本风扇吹起来、手机发烫。
// - 数据旧了由外面给 canvas 加 .stale（去色、半透明），这里不管。
import * as THREE from './vendor/three/three.module.js';
import { OrbitControls } from './vendor/three/addons/OrbitControls.js';
import { RoomEnvironment } from './vendor/three/addons/RoomEnvironment.js';
import { toCreasedNormals } from './vendor/three/addons/BufferGeometryUtils.js';

export const JOINT_NAMES = ['left_hip_yaw', 'left_hip_roll', 'left_hip_pitch', 'left_knee', 'left_ankle',
  'neck_pitch', 'head_pitch', 'head_yaw', 'head_roll', 'mouth',
  'right_hip_yaw', 'right_hip_roll', 'right_hip_pitch', 'right_knee', 'right_ankle'];

const VIEWS = { front34: [-30, 12], back: [180, 12], back34: [205, 14], front: [0, 8],
  drive: [-30, 17] };   // ours ui2 2026-12-08 per Dhruv: the floor views look down a little more, like his Drive card

// ours ui2 2026-12-08 per Dhruv ("a more polished 3D duck ... much classy"): physical materials. The printed shells
// and trim get a satin clear coat (soft highlights that follow the curves), the servos are a touch darker as in his
// render, the soles are matte rubber. Same colours family as before, so every page still reads as the same duck.
// the rubber soles (teal in the CAD export): the parts that touch the floor
const isSole = (rgba) => Math.abs(rgba[0] - 0.54) < 0.04 && Math.abs(rgba[1] - 0.85) < 0.04 && Math.abs(rgba[2] - 0.83) < 0.04;

function materialFor(rgba) {
  const [r, g, b] = rgba;
  const near = (a, bb, c) => Math.abs(r - a) < 0.04 && Math.abs(g - bb) < 0.04 && Math.abs(b - c) < 0.04;
  let color, rough = 0.5, coat = 0, coatRough = 0.4;
  // 9 Dec, his review ("a new 3D duck that looks cool"): matched side by side to his render (design/duck-render.png):
  // deeper servos, a brighter yellow, whiter shells; the light below gives the shells more shape.
  if (near(0.98, 0.71, 0.0)) { color = '#F6B82C'; rough = 0.46; coat = 0.35; coatRough = 0.32; }   // 黄色打印件
  else if (near(0.29, 0.29, 0.29)) { color = '#474B51'; rough = 0.52; coat = 0.12; }                // 舵机
  else if (near(0.35, 0.38, 0.40)) { color = '#3F434A'; rough = 0.5; coat = 0.1; }
  else if (near(0.26, 0.28, 0.30)) { color = '#26292D'; rough = 0.36; coat = 0.2; }
  else if (near(0.54, 0.85, 0.83)) { color = '#72C6BE'; rough = 0.82; }                             // 脚底
  else if (r > 0.75 && g > 0.75 && b > 0.75) { color = '#F2F2EF'; rough = 0.54; coat = 0.25; coatRough = 0.42; } // 白壳
  else color = new THREE.Color(r, g, b).getStyle();
  // phones keep the cheaper standard material (no clear-coat pass per pixel)
  if (PHONE) return new THREE.MeshStandardMaterial({ color: new THREE.Color(color), roughness: rough, metalness: 0, envMapIntensity: 0.9 });
  return new THREE.MeshPhysicalMaterial({ color: new THREE.Color(color), roughness: rough, metalness: 0,
    clearcoat: coat, clearcoatRoughness: coatRough, envMapIntensity: 0.9 });
}

// Phones keep the old cost: no self-shadow pass (40 万面 drawn twice would heat them), pixel ratio 1.5.
const PHONE = typeof matchMedia === 'function' && matchMedia('(pointer: coarse)').matches &&
  typeof screen !== 'undefined' && Math.min(screen.width, screen.height) < 900;

// 模型解码（量化顶点还原 + 折边法线）在手机上要几百毫秒：整页只做一次，切页面回来直接用。
// 几何体所有 Duck3D 共用，不随某一个 dispose 释放。
let modelCache = null;
// 先在后台线程（model-worker.js）里解码、算折边法线，页面不卡；浏览器不支持 worker 才在主线程里算（老办法）
function loadInWorker(base) {
  return new Promise((resolve, reject) => {
    let w;
    try { w = new Worker(new URL('./model-worker.js', import.meta.url)); } catch (e) { reject(e); return; }
    w.onmessage = (e) => {
      w.terminate();
      if (!e.data.ok) { reject(new Error(e.data.error)); return; }
      const geoms = {};
      for (const [name, m] of Object.entries(e.data.meshes)) {
        const g = new THREE.BufferGeometry();
        g.setAttribute('position', new THREE.BufferAttribute(m.position, 3));
        g.setAttribute('normal', new THREE.BufferAttribute(m.normal, 3));
        if (m.index) g.setIndex(new THREE.BufferAttribute(m.index, 1));
        geoms[name] = g;
      }
      window.__model = { cached: !!e.data.cached, at: performance.now() };   // 排查用：模型什么时候好的、是不是读的缓存
      resolve({ mj: e.data.mj, geoms });
    };
    w.onerror = (e) => { w.terminate(); reject(new Error(e.message || 'worker 出错')); };
    w.postMessage({ base: new URL(base, location.href).href });
  });
}
async function loadModel(base) {
  if (!modelCache) {
    modelCache = loadInWorker(base).catch(() => (async () => {
      const mj = await (await fetch(base + 'model.json', { cache: 'no-cache' })).json();
      const bin = await (await fetch(base + 'meshes.bin')).arrayBuffer();
      const geoms = {};
      for (const [name, m] of Object.entries(mj.meshes)) {
        const q = new Int16Array(bin, m.voff, m.nverts * 3);
        const pos = new Float32Array(m.nverts * 3);
        for (let i = 0; i < m.nverts; i++) for (let k = 0; k < 3; k++) {
          const span = m.bbox_max[k] - m.bbox_min[k] || 1;
          pos[i * 3 + k] = m.bbox_min[k] + (q[i * 3 + k] + 32768) / 65535 * span;
        }
        const idx = m.index_bytes === 2 ? new Uint16Array(bin, m.ioff, m.ntris * 3) : new Uint32Array(bin, m.ioff, m.ntris * 3);
        const g = new THREE.BufferGeometry();
        g.setAttribute('position', new THREE.BufferAttribute(pos, 3));
        g.setIndex(new THREE.BufferAttribute(idx, 1));
        geoms[name] = toCreasedNormals(g, Math.PI / 6);     // 去掉面片感
      }
      return { mj, geoms };
    })()).catch((e) => { modelCache = null; throw e; });
  }
  return modelCache;
}

const same = (a, b, eps) => a.length === b.length && a.every((v, i) => Math.abs(v - b[i]) < eps);

export class Duck3D {
  // pageScroll（总览的舞台用，总览重排审查 O2）：总览是要往下刷的首页，舞台不能把滚轮和手指吃掉——
  // 关掉缩放（滚轮留给页面：OrbitControls 在 enableZoom=false 时不 preventDefault），手机上单指留给页面滚动
  // （canvas 的 touch-action 改回 pan-y，单指不转），两个手指转视角；桌面上鼠标照样拖着转。vendor 里的文件不改，构造以后改设置
  // ground (ours ui2 2026-12-08 per Dhruv): 'blob' = the designer's soft contact shadow (default until every page uses
  // ui2), 'floor' = his canvas's grid floor with that shadow (Controller, Motion; floorColors = { line, glow }),
  // 'none' = nothing under the duck; the page draws his CSS drop-shadow instead (Overview, Servos).
  constructor(canvas, { view = 'front34', centerX = 0.61, centerY = 0.5, fill = 0.92, pageScroll = false,
    ground = 'blob', floorColors = null, shadows = !PHONE } = {}) {
    this.ground = ground; this.floorColors = floorColors; this.shadows = shadows;
    this.canvas = canvas;
    canvas.__duck3d = this;   // 排查用（e2e 也看 frames：不在视口就不画）
    this.frames = 0;          // 真画了几帧
    this.view = view;
    this.centerX = centerX;   // 鸭子水平中心放在画面宽度的哪里（给左边的字让位）
    this.centerY = centerY;   // 竖直方向（手机上字在下面，鸭子往上放）
    this.fill = fill;
    this.joints = {};         // 关节名 -> { pivot, axis }（名字跟 robotd 的 JOINT_NAMES 一致）
    this.dirty = true;
    this.ready = false;
    this.renderer = new THREE.WebGLRenderer({ canvas, antialias: true, alpha: true });
    // 40 万面按高分屏全分辨率画，转起来会卡、手机会发烫：最多 1.5 倍（用户 10-18：转动缩放有点卡）
    this.renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, PHONE ? 1.5 : 2));   // ours ui2: sharper on big screens
    // ours ui2 2026-12-08 per Dhruv: the key light casts soft shadows onto the duck itself (under the head shell,
    // between the legs). Only drawn when something changed, like the rest.
    this.renderer.shadowMap.enabled = this.shadows;
    this.renderer.shadowMap.type = THREE.PCFSoftShadowMap;
    this.renderer.setClearColor(0x000000, 0);
    this.renderer.toneMapping = THREE.ACESFilmicToneMapping;
    this.renderer.toneMappingExposure = 1.0;   // 9 Dec: matched to his render
    this.renderer.outputColorSpace = THREE.SRGBColorSpace;
    this.scene = new THREE.Scene();
    const pmrem = new THREE.PMREMGenerator(this.renderer);
    this.scene.environment = pmrem.fromScene(new RoomEnvironment(), 0.04).texture;
    pmrem.dispose();
    this.camera = new THREE.PerspectiveCamera(30, 1, 0.01, 20);
    this.camera.up.set(0, 0, 1);
    this.trunk = new THREE.Group();    // 按 IMU 倾斜的那一层
    this.content = new THREE.Group();
    this.trunk.add(this.content);
    this.scene.add(this.trunk);
    this.controls = new OrbitControls(this.camera, canvas);
    this.controls.enableDamping = true;
    this.controls.enablePan = false;
    this.controls.addEventListener('change', () => { this.dirty = true; });
    this.controls.addEventListener('start', () => { this._snapAt = null; this.onUserMove && this.onUserMove(); });
    this.controls.addEventListener('end', () => { if (this._sel) this._seeThrough(); });
    if (pageScroll) {
      this.controls.enableZoom = false;
      this.controls.touches = { ONE: null, TWO: THREE.TOUCH.DOLLY_ROTATE };   // ONE 不是 ROTATE / PAN：单指什么都不做
      canvas.style.touchAction = 'pan-y';          // OrbitControls 构造时设成了 none（OrbitControls.js:36）
    }
    // 不在屏幕上就不画（审查 O9）：停在 #/pad 时舞台滚出去了，每秒 10 次的状态照样让它 dirty；dirty 留着，回来再画
    this._onScreen = true;
    if (typeof IntersectionObserver !== 'undefined') {
      this._io = new IntersectionObserver((es) => { for (const e of es) this._onScreen = e.isIntersecting; if (this._onScreen) this.dirty = true; });
      this._io.observe(canvas);
    }
    let down = null;
    canvas.addEventListener('pointerdown', (e) => { down = [e.clientX, e.clientY]; });
    canvas.addEventListener('pointerup', (e) => {
      if (!down || !this.onPick || !this.ready) return;
      const moved = Math.hypot(e.clientX - down[0], e.clientY - down[1]);
      down = null;
      if (moved < 6) { const j = this.pick(e.clientX, e.clientY); if (j) this.onPick(j); }
    });
    this.servoOf = {};        // 关节名 -> 那颗舵机的外壳零件
    this._resize = new ResizeObserver(() => this.resize());
    this._resize.observe(canvas);
    this._loop = this._loop.bind(this);
    requestAnimationFrame(this._loop);
  }

  async load(base = 'model/') {
    const { mj, geoms } = await loadModel(base);
    if (this._dead) return;
    const mjq = (q) => new THREE.Quaternion(q[1], q[2], q[3], q[0]);
    const objs = [];
    const jointOf = [];       // 每个 body 归哪个关节带动（自己有关节就是自己，否则跟父 body）
    const soles = [];
    const root = mj.bodies.find((b) => b.parent < 0);
    if (root) { this.trunk.position.set(...root.pos); this.content.position.copy(this.trunk.position).negate(); }
    for (const b of mj.bodies) {
      const node = new THREE.Group();
      node.position.set(...b.pos); node.quaternion.copy(mjq(b.quat));
      let inner = node;
      if (b.joint) {
        const pivot = new THREE.Group(); node.add(pivot); inner = pivot;
        this.joints[b.joint.name] = { pivot, axis: new THREE.Vector3(...b.joint.axis).normalize() };
      }
      jointOf.push(b.joint ? b.joint.name : (b.parent >= 0 ? jointOf[b.parent] : null));
      for (const g of b.geoms) {
        const mesh = new THREE.Mesh(geoms[g.mesh], materialFor(g.rgba));
        mesh.userData.jointOf = jointOf[jointOf.length - 1];
        mesh.userData.servo = g.mesh === 'xl330';
        if (mesh.userData.servo && g.servo_joint) mesh.userData.servoJoint = g.servo_joint;
        mesh.castShadow = mesh.receiveShadow = this.shadows;   // ours ui2 2026-12-08 per Dhruv
        mesh.position.set(...g.pos); mesh.quaternion.copy(mjq(g.quat)); inner.add(mesh);
        if (isSole(g.rgba)) soles.push(mesh);                    // ours ui2 2026-12-08: the rubber soles (see _seat)
      }
      objs.push({ inner });
      if (b.parent < 0) this.content.add(node); else objs[b.parent].inner.add(node);
    }
    this._lights();
    this._mapServos();
    this._trunkZ0 = this.trunk.position.z;
    // up to 160 points per sole, spread over its vertices: enough to find the lowest point of a tilted foot
    this._soles = soles.map((mesh) => {
      const pos = mesh.geometry.getAttribute('position'), step = Math.max(1, Math.floor(pos.count / 160)), pts = [];
      for (let i = 0; i < pos.count; i += step) pts.push(new THREE.Vector3().fromBufferAttribute(pos, i));
      return { mesh, pts };
    });
    this.ready = true;
    this._frame();
    this.dirty = true;
  }

  _lights() {
    // 9 Dec (his render): a stronger key and a weaker fill, so the shells show their shape
    const key = new THREE.DirectionalLight(0xfff0dc, 3.2); key.position.set(0.35, 0.3, 1.4);
    const fill = new THREE.DirectionalLight(0xe4ecff, 0.45); fill.position.set(0.3, -0.8, 0.35);
    const rim = new THREE.DirectionalLight(0xcfe0ff, 1.8); rim.position.set(-0.7, -0.5, 0.6);
    this.scene.add(key, key.target, fill, rim, new THREE.HemisphereLight(0xffffff, 0x2a2b2f, 0.35));
    this.key = key;
    if (this.shadows) {   // ours ui2 2026-12-08 per Dhruv: self-shadow, box fitted around the duck in _frame()
      key.castShadow = true;
      key.shadow.mapSize.set(1024, 1024);   // softer edges, half the cost of 2048
      key.shadow.bias = -0.0002;
      key.shadow.normalBias = 0.0012;
    }
    if (this.ground === 'none') return;
    if (this.ground === 'floor') this._floor();
    // 脚下的软接触阴影：一张径向渐变贴图，不用实时阴影（省 GPU，也没有硬边）
    const c = document.createElement('canvas'); c.width = c.height = 256;
    const ctx = c.getContext('2d');
    const grd = ctx.createRadialGradient(128, 128, 0, 128, 128, 128);
    grd.addColorStop(0, 'rgba(0,0,0,0.55)'); grd.addColorStop(0.5, 'rgba(0,0,0,0.2)'); grd.addColorStop(1, 'rgba(0,0,0,0)');
    ctx.fillStyle = grd; ctx.fillRect(0, 0, 256, 256);
    this.blob = new THREE.Mesh(new THREE.PlaneGeometry(0.3, 0.26),
      new THREE.MeshBasicMaterial({ map: new THREE.CanvasTexture(c), transparent: true, depthWrite: false }));
    this.scene.add(this.blob);
  }

  // ours ui2 2026-12-08 per Dhruv: his canvas's floor (Controller and Motion artboards): fine grid lines that fade out
  // around the duck, over a soft glow. It lies in the scene, so it stays under the feet when the view is turned.
  _floor() {
    // his Drive card: 32 px cells on a floor tilted 70deg, lines #515865 over a #272C34 glow, faded out by a radial mask
    // (opaque to 35%, gone at the edge). Here: 0.6 m of floor, a line every 3 cm, the glow gone 15 cm from the feet and
    // the lines gone by 22 cm, so the floor fades out inside the view (the 3D view is about 36 cm wide at the feet) and no
    // edge is ever cut by the canvas, in dark or light; drawn at 2048 px with mipmaps so the far lines stay smooth.
    // (9 Dec, his review: the old 1.6 m floor filled the whole view and showed as a grey box in light mode.)
    const { line = '#515865', glow = '#272C34' } = this.floorColors || {};
    const N = 2048, cells = 20, span = 0.6;
    const c = document.createElement('canvas'); c.width = c.height = N;
    const ctx = c.getContext('2d');
    const g = ctx.createRadialGradient(N / 2, N / 2, 0, N / 2, N / 2, N * 0.25);
    g.addColorStop(0, glow); g.addColorStop(1, 'rgba(0,0,0,0)');
    ctx.fillStyle = g; ctx.fillRect(0, 0, N, N);
    ctx.strokeStyle = line; ctx.lineWidth = 3;
    for (let i = 0; i <= cells; i++) {
      const x = Math.round((i / cells) * N);
      ctx.beginPath(); ctx.moveTo(x, 0); ctx.lineTo(x, N); ctx.stroke();
      ctx.beginPath(); ctx.moveTo(0, x); ctx.lineTo(N, x); ctx.stroke();
    }
    ctx.globalCompositeOperation = 'destination-in';
    const m = ctx.createRadialGradient(N / 2, N / 2, 0, N / 2, N / 2, N * 0.375);
    m.addColorStop(0, 'rgba(0,0,0,1)'); m.addColorStop(0.27, 'rgba(0,0,0,1)'); m.addColorStop(1, 'rgba(0,0,0,0)');
    ctx.fillStyle = m; ctx.fillRect(0, 0, N, N);
    const tex = new THREE.CanvasTexture(c);
    tex.colorSpace = THREE.SRGBColorSpace;
    tex.anisotropy = this.renderer.capabilities.getMaxAnisotropy();
    tex.generateMipmaps = true; tex.minFilter = THREE.LinearMipmapLinearFilter;
    this.floor = new THREE.Mesh(new THREE.PlaneGeometry(span, span),
      new THREE.MeshBasicMaterial({ map: tex, transparent: true, depthWrite: false, toneMapped: false }));
    this.floor.renderOrder = -1;
    this.scene.add(this.floor);
  }

  /** 关节角：robotd 的 robot.state.joints（弧度，按 JOINT_NAMES 顺序，已经标定过，原样用、不乘方向）。
   *  对应关系 review-impl-plan I13：joints[i] → 模型里名字是 JOINT_NAMES[i] 的那个关节。 */
  setJoints(arr) {
    if (!this.ready || !Array.isArray(arr)) return;
    // 鸭子站着不动时每帧数据几乎一样：没变就不重画（40 万面，一直画会让手机发烫）
    if (this._lastJoints && same(arr, this._lastJoints, 1e-4)) return;
    this._lastJoints = arr.slice();
    arr.forEach((rad, i) => {
      const j = this.joints[JOINT_NAMES[i]];
      if (j && typeof rad === 'number' && isFinite(rad)) j.pivot.quaternion.setFromAxisAngle(j.axis, rad);
    });
    this._seat();
    this.dirty = true;
  }

  /** 机身坐标系里的重力方向（robot.state.safety.gravity，直立时约为 [0, 0, -1]）；null 表示没有数据，保持竖直。
   *  setFromUnitVectors 给的是最短旋转，只有俯仰和横滚，偏航永远为 0（不会转圈）。 */
  setGravity(g) {
    if (!this.ready) return;
    if (!g) { if (this._lastGravity) { this._lastGravity = null; this.trunk.quaternion.identity(); this._seat(); this.dirty = true; } return; }
    if (this._lastGravity && same(g, this._lastGravity, 1e-4)) return;
    this._lastGravity = g.slice();
    const v = new THREE.Vector3(...g);
    if (v.lengthSq() < 1e-6) return;
    this.trunk.quaternion.setFromUnitVectors(v.normalize(), new THREE.Vector3(0, 0, -1));
    this._seat();
    this.dirty = true;
  }

  // ours ui2 2026-12-08 23:40 per Dhruv ("the duck just walks all over the floor"): where a floor is drawn, the lowest
  // point of the soles goes back onto it after every pose or tilt update, so the standing foot stays on the floor and
  // the lifted one rises off it. The duck only moves up or down (nothing slides); the camera and the floor stay put.
  _soleMin() {
    this.trunk.updateMatrixWorld(true);
    const v = this._v || (this._v = new THREE.Vector3());
    let min = Infinity;
    for (const s of this._soles || []) for (const p of s.pts) { v.copy(p).applyMatrix4(s.mesh.matrixWorld); if (v.z < min) min = v.z; }
    return min;
  }
  _seat() {
    if (this.ground !== 'floor' || this._floorZ == null || !this._soles?.length) return;
    this.trunk.position.z = this._trunkZ0;
    const min = this._soleMin();
    if (isFinite(min)) this.trunk.position.z = this._trunkZ0 + (this._floorZ - min);
  }

  setView(view) { this.view = view; this._frame(); }

  // 明确的 CAD 绑定优先，避免嘴部外壳与偏航轴原点靠近而串号；其余保持既有配对。
  _mapServos() {
    this.scene.updateMatrixWorld(true);
    const servos = [];
    this.content.traverse((o) => { if (o.isMesh && o.userData.servo) servos.push(o); });
    const usedM = new Set(), usedJ = new Set();
    const bind = (m, name) => {
      usedM.add(m); usedJ.add(name);
      m.userData.joint = name;
      m.userData.baseColor = m.material.color.clone();
      this.servoOf[name] = m;
    };
    this.servoOf = {};
    for (const m of servos) {
      const name = m.userData.servoJoint;
      if (!name) continue;
      if (!this.joints[name] || usedJ.has(name)) throw new Error(`模型舵机绑定无效或重复：${name}`);
      bind(m, name);
    }
    const pairs = [];
    for (const m of servos) {
      const c = new THREE.Box3().setFromObject(m).getCenter(new THREE.Vector3());
      for (const [name, j] of Object.entries(this.joints)) {
        pairs.push([c.distanceTo(j.pivot.getWorldPosition(new THREE.Vector3())), m, name]);
      }
    }
    pairs.sort((a, b) => a[0] - b[0]);
    for (const [, m, name] of pairs) {
      if (usedM.has(m) || usedJ.has(name)) continue;
      bind(m, name);
    }
  }

  /** 屏幕坐标点到了哪个关节。先只跟 15 颗舵机比（壳挡不住：头壳里那几颗也点得中）；
   *  一颗舵机都没点中，再看点到了哪个零件，算带动它的那个关节。 */
  pick(clientX, clientY) {
    const r = this.canvas.getBoundingClientRect();
    const ndc = new THREE.Vector2((clientX - r.left) / r.width * 2 - 1, -((clientY - r.top) / r.height) * 2 + 1);
    const ray = new THREE.Raycaster();
    ray.setFromCamera(ndc, this.camera);
    const servo = ray.intersectObjects(Object.values(this.servoOf), false)[0];
    if (servo) return servo.object.userData.joint;
    const meshes = [];
    this.content.traverse((o) => { if (o.isMesh) meshes.push(o); });
    const hit = ray.intersectObjects(meshes, false)[0];
    return hit ? hit.object.userData.jointOf || null : null;
  }

  // 选中的舵机被壳挡着（头里那几颗）：挡在前面的零件变半透明，看得见它。换视角松手后重算
  _seeThrough() {
    for (const m of this._ghosted || []) {
      m.material.transparent = false; m.material.opacity = 1; m.material.depthWrite = true; m.material.needsUpdate = true;
    }
    this._ghosted = [];
    if (!this._sel) return;
    this.scene.updateMatrixWorld(true);
    const c = new THREE.Box3().setFromObject(this._sel).getCenter(new THREE.Vector3());
    const dir = c.clone().sub(this.camera.position);
    const dist = dir.length();
    const ray = new THREE.Raycaster(this.camera.position, dir.normalize(), 0, dist);
    const meshes = [];
    this.content.traverse((o) => { if (o.isMesh && o !== this._sel) meshes.push(o); });
    for (const h of ray.intersectObjects(meshes, false)) {
      if (h.distance < dist - 0.004 && !this._ghosted.includes(h.object)) {
        const m = h.object;
        m.material.transparent = true; m.material.opacity = 0.22; m.material.depthWrite = false; m.material.needsUpdate = true;
        this._ghosted.push(m);
      }
    }
    this.dirty = true;
  }

  /** 选中一颗舵机：外壳换成 color（用分组色），上一颗恢复原色。name 为 null 就全部恢复。 */
  select(name, color) {
    if (this._sel && this._sel.userData.baseColor) this._sel.material.color.copy(this._sel.userData.baseColor);
    this._sel = name ? this.servoOf[name] || null : null;
    if (this._sel) this._sel.material.color.set(color || '#2F7CF6');
    this._seeThrough();
    this.dirty = true;
  }

  /** 慢慢转回默认机位（舞台上的「回正」按钮）。 */
  resetView() { this._snapAt = performance.now(); this.dirty = true; }

  _frame() {
    if (!this.ready) return;
    this.scene.updateMatrixWorld(true);
    const box = new THREE.Box3().setFromObject(this.trunk);
    const size = box.getSize(new THREE.Vector3()), center = box.getCenter(new THREE.Vector3());
    // ours ui2 2026-12-08 per Dhruv: with a floor, its height is fixed once (the soles' lowest point in the model's
    // own pose) and _seat() keeps the feet on it; turning the view or resizing never moves it
    if (this.ground === 'floor' && this._floorZ == null && this._soles?.length) {
      const was = this.trunk.position.z; this.trunk.position.z = this._trunkZ0;
      const min = this._soleMin(); this.trunk.position.z = was;
      this._floorZ = isFinite(min) ? min : box.min.z;
    }
    const ground = this._floorZ ?? box.min.z;
    this.blob?.position.set(center.x, center.y, ground + 0.0008);
    this.floor?.position.set(center.x, center.y, ground + 0.0004);   // ours ui2 2026-12-08 per Dhruv
    if (this.key) {   // the key light keeps its direction; its shadow box is fitted around the duck
      this.key.target.position.copy(center);
      this.key.position.copy(center).add(new THREE.Vector3(0.35, 0.3, 1.4).normalize().multiplyScalar(1.2));
      const r = Math.max(size.x, size.y, size.z) * 0.75, cam = this.key.shadow.camera;
      cam.left = -r; cam.right = r; cam.top = r; cam.bottom = -r; cam.near = 0.2; cam.far = 2.4;
      cam.updateProjectionMatrix();
    }
    const [azDeg, elDeg] = VIEWS[this.view] || VIEWS.front34;
    const az = THREE.MathUtils.degToRad(azDeg), el = THREE.MathUtils.degToRad(elDeg);
    const fov = THREE.MathUtils.degToRad(this.camera.fov);
    const dist = (size.z / this.fill) / (2 * Math.tan(fov / 2));
    const look = new THREE.Vector3(center.x, center.y, ground + size.z * 0.5);
    this.home = { pos: new THREE.Vector3(look.x + dist * Math.cos(el) * Math.cos(az), look.y + dist * Math.cos(el) * Math.sin(az), look.z + dist * Math.sin(el)), target: look };
    this.camera.position.copy(this.home.pos);
    this.controls.target.copy(look);
    this.controls.update();
    this._applyOffset();
    this.dirty = true;
  }

  // 让鸭子出现在画面的 (centerX, centerY) 处（给字让位）：平移相机的视锥，不动相机
  _applyOffset() {
    const w = this.canvas.clientWidth || 1, h = this.canvas.clientHeight || 1;
    this.camera.aspect = w / h;
    this.camera.setViewOffset(w, h, (0.5 - this.centerX) * w, (0.5 - this.centerY) * h, w, h);
    this.camera.updateProjectionMatrix();
  }

  resize() {
    const w = this.canvas.clientWidth, h = this.canvas.clientHeight;
    if (!w || !h) return;
    this.renderer.setSize(w, h, false);
    this._applyOffset();
    this.dirty = true;
  }

  _loop(now) {
    if (this._dead) return;
    if (this._snapAt && now > this._snapAt && this.home) {
      // 点了「回正」：慢慢转回默认机位
      this.camera.position.lerp(this.home.pos, 0.18);
      this.controls.target.lerp(this.home.target, 0.18);
      if (this.camera.position.distanceTo(this.home.pos) < 1e-4) this._snapAt = null;
      this.dirty = true;
    }
    if (this.controls.update()) this.dirty = true;
    // 页面切到后台、总览被藏起来（切到别的页）、舞台滚出了屏幕就不画（dirty 留着，回来再画）
    if (this.dirty && this.ready && !document.hidden && this._onScreen && this.canvas.offsetParent !== null) {
      this.renderer.render(this.scene, this.camera); this.dirty = false; this.frames++;
    }
    requestAnimationFrame(this._loop);
  }

  dispose() {
    this._dead = true;
    this._resize.disconnect();
    if (this._io) this._io.disconnect();
    this.controls.dispose();
    // 材质、贴图是这个实例自己的，释放；几何体是共用缓存，不动
    this.scene.traverse((o) => {
      if (o.material) { o.material.map?.dispose(); o.material.dispose(); }
    });
    this.scene.environment?.dispose();
    this.renderer.dispose();
    this.renderer.forceContextLoss();     // 浏览器同时能开的 WebGL 上下文有限，切几次页面就会用完
  }
}
