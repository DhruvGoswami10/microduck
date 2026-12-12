// What the English layer changes on each Preact node (added 2026-12-08 per Dhruv; split out of boot.js the same day
// so it can be tested without a browser). `show(text)` is the translator.
//   - text nodes, and string children of elements
//   - the attributes people read: title, placeholder, aria-label, alt, label
//   - on buttons, the action words (see buttonWords)
// NOT changed: any `value`. Option values are sent back to the page's own logic (the Logs category filter compares
// them with the Chinese category names), so only what people read is translated. (Bug found 8 Dec in review.)
const ATTRS = ['title', 'placeholder', 'aria-label', 'alt', 'label'];

// On a button the same word is an action, not a state: 关闭 alone closes a panel ("Close"); after a mode name
// ("自主模式 · 关闭") it turns the mode off. Elsewhere 关闭 / 开启 are states (Off / On). (Translators' note, 8 Dec.)
function buttonWords(p) {
  if (p.children === '\u5173\u95ed') { p.children = 'Close'; return; }
  if (Array.isArray(p.children) && p.children.length > 1) {
    for (let i = 0; i < p.children.length; i++) {
      if (p.children[i] === '\u5173\u95ed') p.children[i] = 'turn off';
      else if (p.children[i] === '\u5f00\u542f') p.children[i] = 'turn on';
    }
  }
}

export function fixVNode(v, show) {
  if (v.type === null) {
    if (typeof v.props === 'string') v.props = show(v.props);
    return v;
  }
  if (!v.props || typeof v.type !== 'string') return v;
  const p = v.props;
  for (const a of ATTRS) if (typeof p[a] === 'string') p[a] = show(p[a]);
  if (v.type === 'button') buttonWords(p);
  if (typeof p.children === 'string') p.children = show(p.children);
  else if (Array.isArray(p.children)) for (let i = 0; i < p.children.length; i++) if (typeof p.children[i] === 'string') p.children[i] = show(p.children[i]);
  return v;
}
export { ATTRS };
