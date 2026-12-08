import { el, link, usePlayStyles } from "../quest.js";
import { isShowcase, showcasePanel, showcaseTag } from "../showcase.js";
import { routeHash } from "../routes.js";
import { proofEditor } from "./editor.js";
import { splitSource } from "./lean.js";
import { checkProof, listQuests, loadQuest, saveProof } from "./provider.js";
import { workbenchMedia } from "./media.js";
import { renderScratch } from "./scratch.js";
import { toolMenu } from "./tools.js";

function localDraft(quest, original) {
  const key = `mathrpg:workbench:${quest.world}/${quest.name}:${quest.statement_sha256}`;
  let saved;
  try {
    saved = JSON.parse(localStorage.getItem(key));
  } catch {
    saved = null;
  }
  const draft = { proof: typeof saved?.proof === "string" ? saved.proof : original,
    notes: typeof saved?.notes === "string" ? saved.notes : "" };
  return {
    draft,
    persist() {
      try {
        localStorage.setItem(key, JSON.stringify(draft));
        return true;
      } catch {
        return false;
      }
    },
  };
}

function verdictList(verdict) {
  const yesNo = flag => flag ? "Yes" : "No";
  const axioms = verdict.axioms_known
    ? `${verdict.standard_axioms ? "Standard" : "Nonstandard"} (${verdict.axioms.join(", ") || "none"})`
    : "Unknown";
  const entries = [
    ["Compiles", yesNo(verdict.compiles)],
    ["No sorry", verdict.axioms_known ? yesNo(!verdict.sorry) : "Unknown"],
    ["Axioms", axioms],
    ["Statement unchanged", yesNo(verdict.statement_ok)],
    ["Accepted", yesNo(verdict.accepted)],
  ];
  const list = el("dl", null, { class: "check-verdict" });
  for (const [name, value] of entries) list.append(el("dt", name), el("dd", value));
  return list;
}

export function renderWorkbench(root, args, quest, { signal, pause } = {}) {
  const spans = splitSource(quest);
  const { draft, persist } = localDraft(quest, spans.proof);
  const status = el("p", "", { role: "status" });
  const storageStatus = el("p", "", { role: "status" });
  const check = el("button", "Check", { type: "button" });
  const goal = el("pre", "Run a check to see the goal at the cursor.");
  const result = el("div");
  const messages = el("ul", null, { class: "check-messages", "aria-label": "Lean messages" });
  let pending = false;
  let acceptedJob = null;
  let rendering = false;
  let saving = false;
  let saved = false;
  const saveButton = el("button", "Save proof", { type: "button" });
  const saveStatus = el("p", "", { role: "status" });
  const category = el("select", null, { id: "run-category" });
  category.append(...[["", "Choose a category"], ["human", "Human"],
    ["ai-assisted", "AI-assisted"], ["automated", "Automated"]].map(([value, label]) =>
    el("option", label, { value })));
  category.value = "";
  const updateSave = () => {
    saveButton.disabled = !acceptedJob || pending || rendering || saving || saved || !category.value;
  };
  category.addEventListener("change", updateSave);
  updateSave();

  const save = () => {
    const text = persist() ? "" : "Draft storage is unavailable on this device.";
    if (storageStatus.textContent !== text) storageStatus.textContent = text;
  };
  const editor = proofEditor({ ...spans, proof: draft.proof }, {
    onInput(proof) {
      if (draft.proof === proof) return;
      draft.proof = proof;
      acceptedJob = null;
      updateSave();
      save();
      if (result.childElementCount || messages.childElementCount) {
        editor.showMessages([]);
        result.replaceChildren();
        messages.replaceChildren();
        goal.textContent = "Run a check to see the goal for the edited proof.";
        status.textContent = "Proof edited since the last check.";
      }
    },
    onCheck: runCheck,
  });

  async function runCheck() {
    if (pending || saving || quest.available === false) return;
    pending = true;
    acceptedJob = null;
    updateSave();
    check.setAttribute("aria-disabled", "true");
    const snapshot = editor.snapshot();
    const { line, column } = snapshot.cursor;
    status.textContent = "Submitting proof…";
    result.replaceChildren();
    messages.replaceChildren();
    editor.showMessages([]);
    goal.textContent = "Waiting for Lean…";
    try {
      await checkProof({ quest: `${args.world}/${args.name}`, ...snapshot }, job => {
        if (!root.isConnected || signal?.aborted) return;
        if (job.state === "queued") {
          status.textContent = `Queued · ${job.position} ahead`;
        } else if (job.state === "running") {
          status.textContent = "Lean is checking the proof…";
        } else if (snapshot.proof !== draft.proof) {
          status.textContent = "Proof edited during the check. Check again for the current proof.";
          goal.textContent = "Run a check to see the goal for the edited proof.";
        } else {
          status.textContent = job.verdict ? (job.verdict.accepted ? "Accepted by Lean." : "Proof rejected.") :
            `Check ${job.state}${job.detail ? `: ${job.detail}` : ""}.`;
          if (job.limit) status.textContent += ` Lean reached its ${job.limit} limit.`;
          if (job.verdict) {
            if (job.verdict.accepted) acceptedJob = job.job;
            result.replaceChildren(verdictList(job.verdict));
          }
          const items = job.messages ?? [];
          editor.showMessages(items);
          messages.replaceChildren(...items.map(m => el("li",
            `Line ${m.line}, column ${m.column + 1} · ${m.severity} · ${m.text}`)));
          goal.textContent = `Line ${line}, column ${column + 1}\n${job.goal ?? "No goal returned."}`;
        }
      }, { signal, pause });
    } catch (error) {
      if (!signal?.aborted && root.isConnected) {
        status.textContent = `Check could not run. ${error.message}`;
        goal.textContent = "No goal returned.";
      }
    } finally {
      pending = false;
      updateSave();
      check.setAttribute("aria-disabled", String(quest.available === false));
    }
  }

  check.addEventListener("click", runCheck);
  if (quest.available === false) {
    check.setAttribute("aria-disabled", "true");
    status.textContent = `The ${quest.environment} environment is unavailable on this provider.`;
  }
  const notes = el("textarea", null, { id: "proof-notes", rows: "8", spellcheck: "false" });
  notes.value = draft.notes;
  notes.addEventListener("input", () => {
    draft.notes = notes.value;
    save();
  });
  const media = workbenchMedia(quest, notes, { signal, pause, onBusy(value) {
    rendering = value;
    updateSave();
  } });
  saveButton.addEventListener("click", async () => {
    if (saveButton.disabled) return;
    saving = true;
    updateSave();
    saveStatus.textContent = "Saving proof…";
    try {
      const reply = await saveProof({ quest: `${args.world}/${args.name}`, category: category.value,
        check_job: acceptedJob, notes: notes.value, media_jobs: media.attachments() }, signal);
      if (signal?.aborted) return;
      saved = true;
      saveStatus.textContent = reply.writeup_error ? `Proof saved. PDF unavailable: ${reply.writeup_error}` : "Proof saved.";
      saveStatus.append(" ", link("Open journal", routeHash("journal")));
    } catch (error) {
      if (!signal?.aborted) saveStatus.textContent = error.message;
    } finally {
      saving = false;
      updateSave();
    }
  });
  const code = el("section", null, { class: "workbench-code" });
  code.append(el("h2", quest.file), editor.root, check,
    ...(isShowcase() ? [showcaseTag("a check provider to run Lean")] : []), status, result, messages,
    el("label", "Run category", { for: "run-category" }), category, saveButton,
    ...(isShowcase() ? [showcaseTag("a check provider to save and typeset the proof")] : []), saveStatus, storageStatus);
  const side = el("aside");
  side.append(el("h2", "Goal at the cursor"), goal);
  const layout = el("div", null, { class: "workbench-grid" });
  layout.append(code, side);
  root.classList.add("workbench-screen");
  const menu = toolMenu({ lean: layout, notes: media.notesPane, video: media.videoPane });
  root.append(link("Back to quest card", routeHash("quest", args)), menu.root, layout, media.notesPane, media.videoPane);
}

// The workbench's front page: the provider's quests when one answers, and the scratch tools always.
async function showWorkbenchHome(root, status, signal) {
  root.classList.add("workbench-screen");
  let provider = false;
  root.append(el("p", "Write Lean, notes in LaTeX and scenes for videos. The editor and the previews work in this " +
    "browser; checking, typesetting and rendering run on a check provider.", { class: "lede" }));
  const quests = el("section", null, { class: "workbench-quests" });
  quests.append(el("h2", "Quests"), status);
  root.append(quests);
  renderScratch(root, { hasProvider: () => provider });
  try {
    const { quests: list } = await listQuests(signal);
    if (signal?.aborted || !root.isConnected) return;
    provider = true;
    const items = el("ul");
    for (const quest of list) {
      const item = el("li");
      item.append(link(`${quest.name} (${quest.world})`, routeHash("workbenchItem", quest)));
      items.append(item);
    }
    status.textContent = list.length ? "Open a quest to check a proof with Lean, typeset its notes and render videos." :
      "This provider has no quests.";
    quests.append(items);
  } catch {
    if (signal?.aborted) return;
    status.remove();
    quests.append(showcasePanel("Checking proofs with Lean, typesetting PDFs and rendering videos", {
      hint: "On the public demo site this is expected. The scratch tools below work in your browser and you can download what you write.",
      actions: [link("How the workbench works", routeHash("helpTopic", { topic: "workbench" }))],
    }));
  }
}

export async function showWorkbench(root, args = {}, options = {}) {
  usePlayStyles();
  const { signal } = options;
  const status = el("p", "Loading workbench…", { role: "status" });
  root.append(status);
  if (!args.name) return showWorkbenchHome(root, status, signal);
  try {
    const quest = await loadQuest(args, signal);
    if (signal?.aborted || !root.isConnected) return;
    renderWorkbench(root, args, quest, options);
    status.remove();
  } catch (error) {
    if (signal?.aborted) return;
    if (isShowcase()) {
      status.remove();
      root.append(showcasePanel("Opening this quest in the workbench, checking proofs with Lean, typesetting PDFs and rendering videos", {
        hint: "Open your own copy of MathRPG with its check provider to work on this quest.",
        actions: [link("How the workbench works", routeHash("helpTopic", { topic: "workbench" }))],
      }));
    } else {
      status.textContent = error.message;
    }
  }
}
