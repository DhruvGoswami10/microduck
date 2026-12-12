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
