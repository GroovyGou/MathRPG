import { el } from "../quest.js";
import { abbreviation, position, scanLean } from "./lean.js";

function highlight(root, text, tokens, matched = []) {
  const spans = [...tokens, ...matched.map(start => ({ start, end: start + 1, kind: "match" }))]
    .sort((a, b) => a.start - b.start);
  const fragments = [];
  let offset = 0;
  for (const { start, end, kind } of spans) {
    fragments.push(text.slice(offset, start), el("span", text.slice(start, end), { class: `lean-${kind}` }));
    offset = end;
  }
  root.replaceChildren(...fragments, text.slice(offset));
}

function gutterRows(first, count, messages) {
  return Array.from({ length: count }, (_, i) => {
    const line = first + i;
    const row = el("div", line);
    if (messages.has(line)) {
      const severity = messages.get(line);
      row.dataset.severity = severity;
      row.append(el("span", severity === "error" ? " ×" : severity === "warning" ? " !" : " •"));
    }
    return row;
  });
}

function locked(text, first, label) {
  const area = el("div", null, { class: "lean-locked", tabindex: "0", role: "region", "aria-label": label });
  const gutter = el("div", null, { class: "lean-gutter", "aria-hidden": "true" });
  const code = el("pre");
  highlight(code, text, scanLean(text).tokens);
  area.append(gutter, code);
  area.hidden = !text;
  const count = text.split("\n").length;
  return { area, marks: (offset, messages) => gutter.replaceChildren(...gutterRows(first + offset, count, messages)) };
}

// Read-only Lean with the editor's colours (the journal and the scratch views).
export function leanBlock(text, label = "Lean source") {
  const code = el("pre", null, { class: "lean-view", tabindex: "0", role: "region", "aria-label": label });
  highlight(code, text, scanLean(text).tokens);
  return code;
}

export function proofEditor({ before, proof, after }, { onInput, onCheck, labels = {} }) {
  const root = el("div", null, { class: "lean-file" });
  const first = position(before).line;
  const prefix = locked(before, 1, "Read-only Lean source before the proof");
  const suffix = locked(after, first, "Read-only Lean source after the proof");
  const help = el("p", labels.help ?? "Type a symbol abbreviation such as \\to and press Space. Press Ctrl+Enter to check.",
    { id: "proof-help" });
  const label = el("label", labels.label ?? "Editable proof", { for: "lean-proof" });
  const gutter = el("div", null, { class: "lean-gutter", "aria-hidden": "true" });
  const rows = el("div");
  gutter.append(rows);
  const overlay = el("pre", null, { class: "lean-overlay", "aria-hidden": "true" });
  const input = el("textarea", null, {
    id: "lean-proof", wrap: "off", spellcheck: "false", autocapitalize: "off",
    autocomplete: "off", "aria-describedby": "proof-help", "aria-keyshortcuts": "Control+Enter",
  });
  input.value = proof;
  const layer = el("div", null, { class: "lean-input" });
  layer.append(overlay, input);
  const editor = el("div", null, { class: "lean-edit" });
  editor.append(gutter, layer);
  root.append(prefix.area, label, help, editor, suffix.area);

  let messages = new Map();
  let model;
  let lineCount;
  const syncScroll = () => {
    overlay.scrollTop = input.scrollTop;
    overlay.scrollLeft = input.scrollLeft;
    rows.style.transform = `translateY(${-input.scrollTop}px)`;
  };
  const paint = () => {
    const cursor = input.selectionEnd;
    const { pairs, tokens } = model;
    const bracket = pairs.has(cursor - 1) ? cursor - 1 : cursor;
    const matched = input.selectionStart === cursor && pairs.has(bracket) ? [bracket, pairs.get(bracket)] : [];
    highlight(overlay, input.value + "\n ", tokens, matched);
    syncScroll();
  };
  const marks = () => {
    input.rows = Math.max(labels.minRows ?? 3, Math.min(lineCount, labels.maxRows ?? 12));
    prefix.marks(0, messages);
    rows.replaceChildren(...gutterRows(first, lineCount, messages));
    suffix.marks(lineCount - 1, messages);
    syncScroll();
  };
  const repaint = () => {
    model = scanLean(input.value);
    const count = input.value.split("\n").length;
    if (lineCount !== count) {
      lineCount = count;
      marks();
    }
    paint();
  };
  const changed = () => {
    onInput(input.value);
    repaint();
  };

  input.addEventListener("input", changed);
  input.addEventListener("scroll", syncScroll);
  for (const event of ["keyup", "click", "select", "focus"]) input.addEventListener(event, paint);
  input.addEventListener("keydown", event => {
    if (event.isComposing) return;
    if (event.key === "Enter" && event.ctrlKey) {
      event.preventDefault();
      onCheck();
    } else if (event.key === " " && !event.ctrlKey && !event.metaKey && !event.altKey) {
      const start = input.selectionStart;
      const match = abbreviation(input.value, start, input.selectionEnd);
      if (!match) return;
      event.preventDefault();
      // insertText preserves the textarea's native editing history when supported.
      input.setSelectionRange(match.start, start);
      if (!document.execCommand?.("insertText", false, match.text + " ")) {
        input.setRangeText(match.text + " ", match.start, start, "end");
        changed();
      }
    }
  });
  repaint();

  return {
    root,
    snapshot() {
      return { proof: input.value, cursor: position(before + input.value, before.length + input.selectionEnd) };
    },
    showMessages(items) {
      messages = new Map();
      const priority = ["information", "warning", "error"];
      for (const { line, severity } of items) {
        if (priority.indexOf(severity) > priority.indexOf(messages.get(line))) messages.set(line, severity);
      }
      marks();
    },
  };
}
