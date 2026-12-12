"""Our Duck web layer (added 2026-12-08 per Dhruv): English everywhere, the dark theme can't freeze the page,
and the bugs found on 8 Dec stay fixed. Runs the browser modules under node (skipped when node is missing,
e.g. on the duck itself).
"""
import json
import shutil
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
NODE = shutil.which("node")


def node(script):
    r = subprocess.run([NODE, "--input-type=module", "-e", script], cwd=ROOT, capture_output=True, text=True, timeout=120)
    if r.returncode != 0:
        raise AssertionError(r.stdout + r.stderr)
    return r.stdout


I18N = """
import { readFileSync } from 'node:fs';
import { load, tr } from './web/ours/i18n.js';
load(JSON.parse(readFileSync('./web/ours/en.json', 'utf8')));
const out = {};
for (const s of JSON.parse(process.argv.at(-1) ?? '[]')) out[s] = tr(s);
"""


@unittest.skipUnless(NODE, "node not installed")
class EnglishTest(unittest.TestCase):
    def tr(self, *strings):
        script = I18N.replace("JSON.parse(process.argv.at(-1) ?? '[]')", json.dumps(list(strings), ensure_ascii=False)) + \
            "console.log(JSON.stringify(out));"
        return json.loads(node(script))

    def test_every_string_studio_can_show_is_english(self):
        r = subprocess.run([NODE, "ours-tools/i18n_coverage.mjs"], cwd=ROOT, capture_output=True, text=True, timeout=300)
        self.assertEqual(r.returncode, 0, r.stdout[-2000:])
        self.assertIn("still showing Chinese: 0", r.stdout)

    def test_safety_words(self):
        t = self.tr("已卸力", "卸力（急停）", "交还主程序", "舵机")
        self.assertEqual(t["已卸力"], "Limp")
        self.assertEqual(t["卸力（急停）"], "Go limp")
        self.assertIn("robotd", t["交还主程序"])
        self.assertEqual(t["舵机"], "Servos")

    def test_bug_generic_pattern_swallowed_short_text(self):
        # 8 Dec: the pattern "{0}已{1}" turned "已卸力 ✓" into ": Go limp ✓, done"
        self.assertEqual(self.tr("已卸力 ✓")["已卸力 ✓"], "Limp ✓")

    def test_bug_glued_sentences(self):
        # 8 Dec: onboarding glues "text" + "（why）" + "。more"; it came out half Chinese
        s = "还没真按一次 Select 测过（现在测不了：手柄连着：还没配手柄）。只用网页的话：空格就是急停，跟顶上红按钮同一条路，不用测；可以跳过这步"
        out = self.tr(s)[s]
        self.assertNotRegex(out, r"[一-鿿]")
        self.assertIn("Space is the emergency stop", out)

    def test_bug_label_colon_sentence(self):
        s = "十字下：坐下要策略在跑（官方规定）：先点「开始走」，再点坐下"
        out = self.tr(s)[s]
        self.assertTrue(out.startswith("D-pad down: "), out)
        self.assertNotRegex(out, r"[一-鿿]")

    def test_bug_quote_split_pieces(self):
        # 8 Dec: the page splits "A「B」C" into "A「", "B", "」C" to bold B; the first piece stayed Chinese
        s = "主程序文件里写着标过（可能是随包的一号鸭数值或手改的），Studio 这边没有记录：以前用 Studio 的舵机页校过就点「"
        out = self.tr(s)[s]
        self.assertNotRegex(out, r"[一-鿿]")
        self.assertTrue(out.rstrip().endswith('"'), out)

    def test_unknown_text_is_shown_not_blank(self):
        out = self.tr("鸭鸭鸭鸭鸭")["鸭鸭鸭鸭鸭"]
        self.assertTrue(out.strip())

    def test_numbers_fill_in(self):
        self.assertEqual(self.tr("12 秒前")["12 秒前"], "12 s ago")
        self.assertEqual(self.tr("第 12 颗")["第 12 颗"], "servo 12")


VNODE = """
import { fixVNode } from './web/ours/vnode.js';
const show = (t) => (t === '连接' ? 'Connect' : t === '关闭' ? 'Off' : t);
const opt = fixVNode({ type: 'option', props: { value: '连接', children: '连接' } }, show);
const close = fixVNode({ type: 'button', props: { children: '关闭' } }, show);
const mode = fixVNode({ type: 'button', props: { children: ['自主模式', ' · ', '关闭'] } }, show);
const state = fixVNode({ type: 'span', props: { children: '关闭' } }, show);
console.log(JSON.stringify({ opt: opt.props, close: close.props.children, mode: mode.props.children, state: state.props.children }));
"""


@unittest.skipUnless(NODE, "node not installed")
class VNodeTest(unittest.TestCase):
    def test_option_value_round_trips(self):
        # 8 Dec review: translating <option value> broke the Logs category filter (it compares values with the
        # Chinese category names). Only what people read changes.
        r = json.loads(node(VNODE))
        self.assertEqual(r["opt"]["value"], "连接")
        self.assertEqual(r["opt"]["children"], "Connect")

    def test_button_words_are_actions(self):
        r = json.loads(node(VNODE))
        self.assertEqual(r["close"], "Close")
        self.assertEqual(r["mode"][2], "turn off")
        self.assertEqual(r["state"], "Off")

    def test_dictionary_fetch_has_a_time_limit(self):
        src = (ROOT / "web" / "ours" / "boot.js").read_text(encoding="utf-8")
        self.assertIn("setTimeout(() => ctl.abort(), 2500)", src)


THEME = """
globalThis.localStorage = { getItem: () => null, setItem() {} };
const { mapColors } = await import('./web/ours/theme.js');
const out = {};
for (const [c, role] of JSON.parse(process.argv.at(-1))) {
  const once = mapColors(c, role), twice = mapColors(once, role);
  out[c + '|' + role] = [once, twice];
}
console.log(JSON.stringify(out));
"""


@unittest.skipUnless(NODE, "node not installed")
class ThemeTest(unittest.TestCase):
    def run_theme(self, pairs):
        script = THEME.replace("JSON.parse(process.argv.at(-1))", json.dumps(pairs))
        return json.loads(node(script))

    def test_white_card_goes_dark_and_black_text_goes_light(self):
        r = self.run_theme([["#FFFFFF", "bg"], ["#1D1D1F", "text"]])
        self.assertTrue(r["#FFFFFF|bg"][0].startswith("rgb(2") or r["#FFFFFF|bg"][0].startswith("rgb(3"), r)
        self.assertTrue(r["#1D1D1F|text"][0].startswith("rgb(2"), r)

    def test_shadows_and_strong_colours_kept(self):
        r = self.run_theme([["rgba(0,0,0,.35)", "shadow"], ["#D70015", "bg"]])
        self.assertEqual(r["rgba(0,0,0,.35)|shadow"][0], "rgba(0, 0, 0, 0.35)")
        self.assertEqual(r["#D70015|bg"][0], "rgb(215, 0, 21)")

    def test_mapping_twice_is_not_the_same_as_once(self):
        # why theme.js remembers what it wrote: mapping its own output again flips the colour back
        r = self.run_theme([["#FFFFFF", "bg"]])
        self.assertNotEqual(r["#FFFFFF|bg"][0], r["#FFFFFF|bg"][1])

    def test_theme_guards_its_own_writes(self):
        src = (ROOT / "web" / "ours" / "theme.js").read_text(encoding="utf-8")
        # 8 Dec: the page froze, recolouring inline styles forever. Guards: per-property memory + a hard budget.
        self.assertIn("mine(el, 'css:' + prop, v)", src)
        self.assertIn("function overBudget(el)", src)
        self.assertIn("fixElement(m.target, false)", src)


class PhotosAndNoEmojiTest(unittest.TestCase):
    def test_his_photos_ship(self):
        for name in ("duck.jpg", "duck-avatar.jpg", "camera-module.jpg", "boards.jpg"):
            p = ROOT / "web" / "ours" / "photos" / name
            self.assertTrue(p.is_file() and p.stat().st_size > 3000, name)

    def test_no_emoji_in_our_files(self):
        import re
        emoji = re.compile("[\U0001F300-\U0001FAFF☀-⛿⭐]")
        for p in (ROOT / "web" / "ours").glob("*.*"):
            if p.suffix in (".js", ".css"):
                self.assertIsNone(emoji.search(p.read_text(encoding="utf-8")), p.name)


if __name__ == "__main__":
    unittest.main()


# added 2026-12-08 per Dhruv (ui2 phone screens): the server trims unchanged heavy parts between full frames
# (onboarding_same / lists_same). Bug found 8 Dec: the phone replaced whole frames, so its setup checklist and the
# Controller's skills / sounds / head / routines lists were there only once a second.
FRAMES = """
import { mergeState, mergePad } from './web/ours/ui2/frames.js';
const st1 = { t: 'state', onboarding: { rows: [{ key: 'a' }] }, posture: 'holding' };
const st2 = mergeState(st1, { t: 'state', onboarding_same: true, posture: 'policy' });
const pd1 = { t: 'pad', motion: { skills: [{ name: 'roulade' }], sounds: [{ tag: 'chirp' }], actions: [{ id: 'nod' }], combos: [{ id: 'hello' }], posture: 'holding' } };
const pd2 = mergePad(pd1, { t: 'pad', lists_same: true, motion: { posture: 'policy' } });
const pd3 = mergePad(pd2, { t: 'pad', motion: { skills: [], posture: 'policy' } });
console.log(JSON.stringify({ st2, pd2, pd3, first: mergePad(null, { t: 'pad', lists_same: true, motion: {} }) }));
"""


@unittest.skipUnless(NODE, "node not installed")
class FramesTest(unittest.TestCase):
    def test_trimmed_frames_keep_the_last_lists(self):
        r = json.loads(node(FRAMES))
        self.assertEqual(r["st2"]["onboarding"], {"rows": [{"key": "a"}]})
        self.assertEqual(r["st2"]["posture"], "policy")
        self.assertEqual(r["pd2"]["motion"]["skills"], [{"name": "roulade"}])
        self.assertEqual(r["pd2"]["motion"]["combos"], [{"id": "hello"}])
        self.assertEqual(r["pd2"]["motion"]["posture"], "policy")
        self.assertEqual(r["pd3"]["motion"]["skills"], [])          # a full frame replaces the lists
        self.assertNotIn("skills", r["first"]["motion"])             # nothing to keep yet: the frame as it came

    def test_desktop_and_phone_share_the_one_merge(self):
        desk = (ROOT / "web/app.js").read_text(encoding="utf-8")
        phone = (ROOT / "web/m/app.js").read_text(encoding="utf-8")
        for src in (desk, phone):
            self.assertIn("mergeState(prev, m)", src)
            self.assertIn("mergePad(prev, m)", src)
        self.assertNotIn("PAD_HEAVY", desk)                          # one owner: ours/ui2/frames.js
        server = (ROOT / "studio/app.py").read_text(encoding="utf-8")
        self.assertIn('PAD_HEAVY = ("skills", "actions", "combos", "sounds")', server)


class PhoneControllerTest(unittest.TestCase):
    """ui2 phone Controller (added 2026-12-08 per Dhruv). The full drive check is tests/phone_ui2_demo_check.mjs
    (needs the :8092 demo); these guard the 8 Dec bugs in the source."""

    def src(self, rel):
        return (ROOT / rel).read_text(encoding="utf-8")

    def test_bug_pad_area_reopened_on_every_connect(self):
        # 8 Dec: opening the phone straight onto #/pad sent "drive open" before the socket was up; the duck then
        # refused routines ("this page isn't on the controller section") and dropped the pads
        g = self.src("web/m/gamepad.js")
        self.assertIn("if (link.status === 'open') enter();", g)
        self.assertIn("m.t === '_status' && m.status === 'open') enter();", g)
        self.assertRegex(g, r"const enter = \(\) => \{\s*link\.cmd\('pad\.op', \{ op: 'drive', open: true \}")

    def test_bug_routine_and_head_names(self):
        # 8 Dec: routines and head motions are named by `name` (pad_drive combo_row), not `label`: the buttons were blank
        g = self.src("web/m/gamepad.js")
        self.assertIn("label: x.name, ok: x.ok", g)
        self.assertIn("label: x.name, text: x.text", g)
        self.assertIn('return {"id": c["id"], "name": c["name"]', self.src("studio/pad_drive.py"))

    def test_one_seq_counter_per_phone_connection(self):
        # the server checks one seq counter per connection across channels: the phone must not use pad.js's counter
        for rel in ("web/m/gamepad.js", "web/m/actions.js"):
            self.assertNotIn("../pad.js", self.src(rel))


class DemoDuckTest(unittest.TestCase):
    """added 2026-12-09 per Dhruv's review: the demo duck replayed its recorded walk nonstop, so on screen it marched
    in place whatever was pressed. --still-unless-moving (used by ours-ui2/demo_ui2.sh) walks only while driven."""

    def test_walks_only_while_driven(self):
        import sys
        import time
        sys.path.insert(0, str(ROOT / "dev"))
        import fake_robotd as F
        fx = str(ROOT / "ours-demo/his-duck-7dec.jsonl")
        fake = F.FakeRobotd(fx, "holding", None, still_unless_moving=True)
        self.assertTrue(fake._walk_idx and fake._stand_idx)
        a, _ = fake._still_frame(0, 0)
        b, _ = fake._still_frame(7, 0)
        self.assertEqual(a["joints"], b["joints"])                  # holding: frozen
        fake.posture = "policy"
        fake._move_v, fake._move_at = [0.2, 0.0, 0.0], time.monotonic()
        f, k = fake._still_frame(0, 0)
        self.assertEqual(k, 1)                                        # walking part of the recording
        self.assertEqual(f["move"]["applied"], [0.2, 0.0, 0.0])       # Studio sees "walking"
        fake._move_at -= 1.0                                          # the move went stale (deadman 0.5 s)
        f, k = fake._still_frame(0, 0)
        self.assertEqual(k, 0)
        self.assertFalse(F.FakeRobotd(fx, "holding", None).still)     # tests keep the old stream

    def test_demo_script_uses_it(self):
        self.assertIn("--still-unless-moving", (ROOT / "ours-ui2/demo_ui2.sh").read_text(encoding="utf-8"))


class ControllerKeysTest(unittest.TestCase):
    """added 2026-12-09 per Dhruv's review: his Controller artboard shows a key on every button. One table in pad.js
    drives the badges and the keys; this pins it to his design."""

    def test_key_table_matches_his_design(self):
        import re
        src = (ROOT / "web/pad.js").read_text(encoding="utf-8")
        table = src[src.index("const ACTION_KEYS = ["):src.index("];", src.index("const ACTION_KEYS = ["))]
        rows = re.findall(r"\['(\w+)', '(.)', '(\w+)', '(\w+)'\]", table)
        codes = [r[0] for r in rows]
        self.assertEqual(len(codes), len(set(codes)), "a key is used twice")
        caps = {(r[2], r[3]): r[1] for r in rows}
        want = {("state", "stand"): "Z", ("state", "walk"): "X", ("state", "walk_stop"): "C", ("state", "sit"): "V",
                ("skill", "ground_pick"): "1", ("skill", "roulade"): "2", ("skill", "kick_left"): "3",
                ("skill", "kick_right"): "4", ("skill", "roller_stand"): "5",
                ("sound", "chirp"): "6", ("sound", "greet"): "7", ("sound", "inquire"): "8", ("sound", "coo"): "9",
                ("sound", "alarm"): "0", ("sound", "peck"): "-",
                ("hold", "nod"): "N", ("hold", "shake"): "H", ("hold", "tilt"): "T", ("hold", "mouth"): "M",
                ("hold", "hello"): "Y", ("hold", "happy"): "U", ("hold", "ask"): "I", ("hold", "no"): "O", ("hold", "kicks"): "P"}
        self.assertEqual(caps, want)
        for word in ("W A S D", "Q E"):
            for k in word.split():
                self.assertIn(f"Key{k}", src)                         # the pads' keys are in KEYMAP
        self.assertIn("ArrowUp: ['ly', -1]", src)                     # the head arrows
        # the keys go through the one pad-zone handler and stop with "release all"
        self.assertIn("if (S.onAction) S.onAction(null, false);", src)
