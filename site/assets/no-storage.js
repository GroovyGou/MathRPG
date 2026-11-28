// MathRPG demo site: keep nothing in the browser (design/go-live.md §5). tools/demo_site.py loads this before every game
// script. The game's saves, settings and drafts then live in memory and end when the tab closes; the browser's own
// localStorage and sessionStorage are never touched. A copy of the game run from your own machine (tools/serve.py)
// does not load this file and keeps its saves in your browser as before.
(() => {
  "use strict";
  const memory = () => {
    const items = new Map();
    return Object.freeze({
      get length() { return items.size; },
      key: i => [...items.keys()][i] ?? null,
      getItem: k => (items.has(String(k)) ? items.get(String(k)) : null),
      setItem: (k, v) => { items.set(String(k), String(v)); },
      removeItem: k => { items.delete(String(k)); },
      clear: () => { items.clear(); },
    });
  };
  for (const name of ["localStorage", "sessionStorage"]) {
    try {
      Object.defineProperty(window, name, { value: memory(), configurable: false, enumerable: true });
    } catch (e) {
      // The browser refused to replace it: say so on the console; the privacy page's promise depends on this file.
      console.error(`MathRPG demo: could not replace ${name}`, e);
    }
  }
})();
