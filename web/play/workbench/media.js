import { el } from "../quest.js";
import { isShowcase, showcaseTag } from "../showcase.js";
import { assetLoader, jobAsset, runJob } from "./provider.js";
import { notesHTML } from "./tex.js";
import { checkArgument, scenePreview } from "./scene.js";
import { templates } from "./scene-templates.js";

const button = label => el("button", label, { type: "button" });
const options = ["write", "replace", "highlight", "pause"];
const modes = [
  ["card", "Card scene of this quest"],
  ["replay", "Replay of my proof steps"],
  ["argument", "My argument"],
];

function labeled(parent, text, control) {
  const label = el("label", text);
  label.append(control);
  parent.append(label);
  return control;
}

// `initial`: saved steps to restore; `onChange` runs after every edit; `onTemplate` gets a chosen template.
export function argumentEditor(initial = [], onUserChange = () => {}, { onTemplate = () => {} } = {}) {
  const editor = el("div", null, { class: "argument-steps" });
  const steps = el("div");
  const add = button("Add step");
  const rows = [];
  const problems = el("ul", null, { class: "scene-problems", "aria-live": "polite" });
  const ready = el("p", "", { class: "scene-ready" });
  const onChange = () => {
    showProblems();
    onUserChange();
  };
  // Ready-made scenes, grouped; choosing one replaces the steps.
  const picker = el("div", null, { class: "template-picker" });
  const choice = el("select", null, { id: "scene-template", "aria-label": "Scene template" });
  choice.append(el("option", "Choose a ready-made scene…", { value: "" }));
  const groups = new Map();
  for (const item of templates) {
    if (!groups.has(item.group)) {
      const group = el("optgroup", null, { label: item.group });
      groups.set(item.group, group);
      choice.append(group);
    }
    groups.get(item.group).append(el("option", item.title, { value: item.id }));
  }
  choice.value = "";
  const use = button("Use template");
  use.addEventListener("click", () => {
    const item = templates.find(entry => entry.id === choice.value);
    if (!item) return;
    set(item.steps);
    onTemplate(item);
    onChange();
  });
  picker.append(el("label", "Templates", { for: "scene-template" }), choice, use);
  function addStep(values = {}) {
    const row = el("fieldset");
    const title = el("legend");
    row.append(title);
    const kind = labeled(row, "Transform", el("select"));
    for (const name of options) kind.append(el("option", name, { value: name }));
    const tex = labeled(row, "Expression (TeX)", el("input", null, { maxlength: 400, spellcheck: "false" }));
    const caption = labeled(row, "Caption", el("input", null, { maxlength: 240 }));
    const fields = {};
    for (const [key, label] of [["from", "Replace term"], ["to", "With"], ["term", "Highlight term"]]) {
      fields[key] = labeled(row, label, el("input", null, { maxlength: 400, spellcheck: "false" }));
    }
    const update = () => {
      fields.from.parentNode.hidden = fields.to.parentNode.hidden = kind.value !== "replace";
      fields.term.parentNode.hidden = kind.value !== "highlight";
    };
    kind.value = options.includes(values.transform?.kind) ? values.transform.kind : "write";
    tex.value = values.tex ?? "";
    caption.value = values.caption ?? "";
    fields.from.value = values.transform?.from ?? "";
    fields.to.value = values.transform?.to ?? "";
    fields.term.value = values.transform?.term ?? "";
    kind.addEventListener("change", () => { update(); onChange(); });
    for (const input of [tex, caption, fields.from, fields.to, fields.term]) input.addEventListener("input", () => onChange());
    update();
    const remove = button("Remove step");
    row.append(remove);
    const entry = {
      title, remove,
      read(previous) {
        const transform = { kind: kind.value };
        let expression = tex.value;
        if (kind.value === "replace") {
          transform.from = fields.from.value;
          transform.to = fields.to.value;
          if (!expression && previous && transform.from && transform.to) {
            expression = previous.replace(transform.from, () => transform.to);
          }
        }
        if (kind.value === "highlight") transform.term = fields.term.value;
        return { tex: expression || (kind.value === "pause" || kind.value === "highlight" ? previous : ""),
          caption: caption.value, transform };
      },
    };
    remove.addEventListener("click", () => {
      rows.splice(rows.indexOf(entry), 1);
      row.remove();
      refresh();
      onChange();
    });
    rows.push(entry);
    steps.append(row);
    refresh();
  }

  function refresh() {
    for (const [i, entry] of rows.entries()) {
      entry.title.textContent = `Step ${i + 1}`;
      entry.remove.disabled = rows.length === 1;
    }
    add.disabled = rows.length === 20;
  }

  function read() {
    const result = [];
    for (const row of rows) result.push(row.read(result.at(-1)?.tex));
    return result;
  }
  function set(values) {
    for (const entry of rows.splice(0)) entry.remove.parentNode?.remove();
    for (const step of values.slice(0, 20)) addStep(step);
    if (!rows.length) addStep();
  }
  function showProblems() {
    const found = checkArgument(read());
    problems.replaceChildren(...found.map(({ step, text }) => el("li", step ? `Step ${step}: ${text}` : text)));
    ready.textContent = found.length ? "" : "Ready for Manim: the check provider will accept these steps.";
  }

  add.addEventListener("click", () => { addStep(); onChange(); });
  editor.append(picker, steps, add, problems, ready);
  if (initial.length) for (const step of initial.slice(0, 20)) addStep(step);
  else addStep();
  showProblems();
  return { root: editor, read, set };
}

// The notes as the browser draws them (our own LaTeX subset, MathML); "Typeset" makes the PDF with real LaTeX.
// The preview is a white page with black type, like a PDF; "White on black" turns every page dark.
// The choice is kept in this browser (on the demo site: for this tab only).
const pageKey = "mathrpg:tex-page";
function readPage() {
  try {
    return globalThis.localStorage?.getItem(pageKey) === "dark" ? "dark" : "paper";
  } catch {
    return "paper";
  }
}

export function texPage(box) {
  box.setAttribute("data-page", readPage());
  return box;
}

export function pageToggle() {
  const toggle = el("button", "White on black", { type: "button", class: "page-toggle",
    "aria-pressed": String(readPage() === "dark") });
  toggle.addEventListener("click", () => {
    const next = readPage() === "dark" ? "paper" : "dark";
    try { globalThis.localStorage?.setItem(pageKey, next); } catch { /* kept for this page only */ }
    for (const page of document.querySelectorAll?.("[data-page]") ?? []) page.setAttribute("data-page", next);
    for (const button of document.querySelectorAll?.(".page-toggle") ?? []) button.setAttribute("aria-pressed", String(next === "dark"));
  });
  return toggle;
}

// Typeset keeps at most this many pages (server/media.py MAX_PAGES).
export const TYPESET_PAGES = 20;
export const pageLimits = "The preview is drawn here, in this browser, as one continuous page: an approximation of " +
  `LaTeX, not the typeset result. Typeset runs real LaTeX on the check provider and shows at most ${TYPESET_PAGES} pages.`;

export function notesPreview(source, { label = "Preview" } = {}) {
  const root = el("div", null, { class: "notes-preview" });
  const box = texPage(el("div", null, { class: "tex-preview", "aria-live": "off" }));
  const note = el("p", "", { class: "dim" });
  const head = el("div", null, { class: "preview-head" });
  head.append(el("h3", label), pageToggle());
  root.append(head, el("p", pageLimits, { class: "dim page-limits" }), box, note);
  let pending = 0;
  const draw = () => {
    pending = 0;
    const { html, unknown } = notesHTML(source.value);
    box.innerHTML = html || '<p class="dim">The preview of your notes appears here.</p>';
    note.textContent = unknown.length ? `Not drawn in the preview: ${unknown.slice(0, 8).join(", ")}` +
      `${unknown.length > 8 ? " …" : ""}. Typeset uses LaTeX on the check provider.` : "";
  };
  source.addEventListener("input", () => {
    if (!pending) pending = (globalThis.requestAnimationFrame ?? setTimeout)(draw);
  });
  draw();
  return { root, draw };
}

export function workbenchMedia(quest, notes, { signal, pause, onBusy }) {
  const asset = assetLoader(signal);
  const key = `${quest.world}/${quest.name}`;
  let active = false;
  let notePreview = null;
  const videos = [];

  const typeset = button("Typeset notes");
  const notesStatus = el("p", "", { role: "status" });
  const pages = el("div", null, { class: "notes-pages" });
  const notesPane = el("section", null, { class: "workbench-notes" });
  const source = el("div");
  source.append(el("label", "Notes (LaTeX source)", { for: "proof-notes" }), notes, typeset,
    ...(isShowcase() ? [showcaseTag("a check provider to typeset a PDF")] : []), notesStatus);
  const live = notesPreview(notes);
  const preview = el("div", null, { class: "notes-side" });
  preview.append(live.root, pages);
  notesPane.append(el("h2", "Notes"), source, preview);

  const videoPane = el("section", null, { class: "workbench-video" });
  videoPane.append(el("h2", "Video"));
  const mode = labeled(videoPane, "Scene", el("select"));
  mode.append(...modes.map(([value, label]) => el("option", label, { value })));
  mode.value = "card";
  const sceneView = scenePreview({ title: "My argument" });
  const argument = argumentEditor([], () => sceneView.update(argument.read()));
  const argumentPane = el("div", null, { class: "argument-pane" });
  argumentPane.append(argument.root, sceneView.root);
  argumentPane.hidden = true;
  sceneView.update(argument.read());
  mode.addEventListener("change", () => { argumentPane.hidden = mode.value !== "argument"; });
  const render = button("Render video");
  const videoStatus = el("p", "", { role: "status" });
  const players = el("div", null, { class: "workbench-videos" });
  videoPane.append(el("p", "A video is a picture, not a proof. Manim renders it on the check provider; the preview below is drawn in this browser.", { class: "dim" }), argumentPane, render,
    ...(isShowcase() ? [showcaseTag("a check provider to render with Manim")] : []), videoStatus, players);

  async function run(path, payload, status, show) {
    if (active) return;
    active = true;
    typeset.disabled = render.disabled = true;
    onBusy(true);
    status.textContent = "Submitting…";
    try {
      const job = await runJob(path, { quest: key, ...payload }, reply => {
        if (reply.state === "queued") status.textContent = `Queued · ${reply.position} ahead`;
        if (reply.state === "running") status.textContent = "Rendering…";
      }, { signal, pause });
      if (!job || signal?.aborted) return;
      const messages = (job.messages ?? []).map(m => m.line == null ? m.text : `Line ${m.line} · ${m.text}`);
      const statusDetail = job.state === "done" ? await show(job) : null;
      if (!signal?.aborted) {
        status.textContent = [statusDetail ?? job.detail ?? (job.state === "done" ? "Ready." :
          job.limit === "time" ? "Render reached its time limit." : `Render ${job.state}.`), ...messages].join("\n");
      }
    } catch (error) {
      if (!signal?.aborted) status.textContent = error.message;
    } finally {
      active = false;
      typeset.disabled = false;
      render.disabled = videos.length >= 19;
      onBusy(false);
    }
  }

  notes.addEventListener("input", () => {
    if (notePreview && notePreview.tex !== notes.value) notesStatus.textContent = "Preview is from an earlier draft.";
  });
  typeset.addEventListener("click", () => {
    const tex = notes.value;
    return run("/api/notes/render", { tex }, notesStatus, async job => {
      const preview = [];
      const urls = [];
      try {
        for (const file of job.files.filter(file => file.type === "image/svg+xml")) {
          const url = await asset.load(jobAsset(job.job, file.name));
          urls.push(url);
          preview.push(el("img", null, { src: url, alt: `Notes page ${preview.length + 1}` }));
        }
      } catch (error) {
        urls.forEach(asset.release);
        throw error;
      }
      notePreview?.urls.forEach(asset.release);
      notePreview = { tex, id: job.job, urls };
      pages.replaceChildren(...preview);
      return notes.value !== tex ? "Preview is from an earlier draft." : null;
    });
  });

  render.addEventListener("click", () => {
    if (videos.length >= 19) return;
    const title = modes.find(([value]) => value === mode.value)[1];
    const payload = mode.value === "argument" ? {
      spec: { spec: "mathrpg-scene/1", kind: "argument", id: "argument", layer: "V0", title,
        seed: "0000000000000000", banner: "picture, not proof", sources: [], steps: argument.read() },
    } : { mode: mode.value };
    return run("/api/video", payload, videoStatus, async job => {
      const movie = job.files.find(file => file.type === "video/mp4");
      const url = await asset.load(jobAsset(job.job, movie.name));
      videos.push(job.job);
      const item = el("div");
      const remove = button("Remove video");
      remove.addEventListener("click", () => {
        videos.splice(videos.indexOf(job.job), 1);
        asset.release(url);
        item.remove();
        if (!active) render.disabled = false;
      });
      item.append(el("video", null, { src: url, controls: "", preload: "metadata", "aria-label": title }), remove);
      players.append(item);
    });
  });

  return { notesPane, videoPane,
    attachments: () => notePreview?.tex === notes.value ? [notePreview.id, ...videos] : [...videos] };
}
