// Our Duck Studio ui2 (added 2026-12-08 per Dhruv): the one place that rebuilds whole frames from the server's
// trimmed ones. Between full frames the server leaves unchanged heavy parts out (studio/app.py: state frames carry
// onboarding_same instead of the setup checklist; pad frames carry lists_same instead of the PAD_HEAVY lists), and
// the page keeps its last copy. The desktop (app.js) and the phone (m/app.js) both use this; before, the desktop did
// it inline and the phone did not do it at all, so the phone's checklist and action lists showed up once a second.
export const PAD_HEAVY = ['skills', 'actions', 'combos', 'sounds'];   // same names as PAD_HEAVY in studio/app.py

export function mergeState(prev, m) {
  return m.onboarding_same && prev ? { ...m, onboarding: prev.onboarding } : m;
}

export function mergePad(prev, m) {
  if (!m.lists_same || !prev?.motion) return m;
  const keep = Object.fromEntries(PAD_HEAVY.filter((k) => k in prev.motion).map((k) => [k, prev.motion[k]]));
  return { ...m, motion: { ...m.motion, ...keep } };
}
