export const LOADING = /^Loading\b/;
export const SHOW_AFTER = 200;

export function isLoading(root) {
  for (const node of root.querySelectorAll('[role="status"]')) {
    if (node.closest?.("#tools-drawer, [hidden]")) continue;
    if (LOADING.test((node.textContent ?? "").trim())) return true;
  }
  return false;
}

export function watchLoading(root, overlay, { delay = SHOW_AFTER, schedule = setTimeout, cancel = clearTimeout,
  observe = callback => new MutationObserver(callback) } = {}) {
  let showTimer = null;
  let pending = null;
  const show = on => {
    overlay.toggleAttribute("data-on", on);
    if (on) root.setAttribute("aria-busy", "true");
    else root.removeAttribute("aria-busy");
  };
  const update = () => {
    pending = null;
    if (isLoading(root)) {
      if (overlay.hasAttribute("data-on") || showTimer !== null) return;
      showTimer = schedule(() => {
        showTimer = null;
        show(isLoading(root));
      }, delay);
      return;
    }
    if (showTimer !== null) cancel(showTimer);
    showTimer = null;
    show(false);
  };
  const observer = observe(() => {
    if (pending === null) pending = schedule(update, 50);
  });
  observer.observe(root, { childList: true, subtree: true, characterData: true });
  update();
  return {
    update,
    stop() {
      observer.disconnect();
      if (showTimer !== null) cancel(showTimer);
      if (pending !== null) cancel(pending);
      show(false);
    },
  };
}
