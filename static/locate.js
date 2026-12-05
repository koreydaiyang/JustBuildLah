/* HomeSteps "find it in the photo" (Developer B, added with A's agreement).

   When a parent adds an object by hand, ask Google AI where it is in the photo so it
   gets a box the parent can review like the detected ones. The answer is only a
   proposal: nothing is saved until the parent confirms the list, and if nothing is
   found the object simply stays without a highlight. */

export function locateAdded(ctx, root, { scanId, object, isListed, render }) {
  // Local mock and sample mode have no vision model to ask.
  if (ctx.isMock || (ctx.state.health && ctx.state.health.demo_mode)) return;
  ctx.api(`/api/home/scans/${encodeURIComponent(scanId)}/locate`, {
    method: 'POST',
    body: { label: object.label, photo_id: object.photo_id },
  }).then((found) => {
    if (!found || !Array.isArray(found.bbox) || !isListed() || object.bbox) return;
    object.bbox = found.bbox;
    // The page redraws itself from scratch; put the cursor back where the parent was typing.
    const active = document.activeElement;
    const nameOf = (node) => node.getAttribute('aria-label') || node.getAttribute('placeholder');
    const name = active && root.contains(active) && active.tagName === 'INPUT' ? nameOf(active) : null;
    const caret = name && active.type === 'text' ? active.selectionStart : null;
    render();
    if (name) {
      const again = [...root.querySelectorAll('input')].find((node) => nameOf(node) === name);
      if (again) {
        again.focus();
        if (caret !== null) { try { again.setSelectionRange(caret, caret); } catch {} }
      }
    }
    if (ctx.showToast) ctx.showToast(`Found "${object.label}" in the photo. Check the box is right.`);
  }).catch(() => {});
}
