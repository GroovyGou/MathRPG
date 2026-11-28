import { el, link, usePlayStyles } from "./quest.js";
import { routeHash } from "./routes.js";
import { assetLoader, journalAsset, listJournal } from "./workbench/provider.js";
import { leanBlock } from "./workbench/editor.js";
import { notesHTML } from "./workbench/tex.js";
import { scratchSummary } from "./workbench/scratch.js";
import { pageToggle, texPage } from "./workbench/media.js";

const categories = { human: "Human", "ai-assisted": "AI-assisted", automated: "Automated" };
const button = label => el("button", label, { type: "button" });

// Shows a saved text file under the proof: Lean in the editor's colours, LaTeX as the browser preview.
function reader(label, file, asset, view, signal, show) {
  const action = button(label);
  action.disabled = !file;
  action.addEventListener("click", async () => {
    if (view.dataset.open === label) {
      view.replaceChildren();
      view.dataset.open = "";
      return;
    }
    action.disabled = true;
    try {
      const text = await asset.text(journalAsset(file.path));
      if (signal?.aborted) return;
      view.replaceChildren(show(text));
      view.dataset.open = label;
    } catch (error) {
      if (!signal?.aborted) view.replaceChildren(el("p", error.message, { role: "status" }));
    } finally {
      action.disabled = false;
    }
  });
  return action;
}

function writeupView(text) {
  const wrap = el("div");
  const box = texPage(el("div", null, { class: "tex-preview" }));
  box.innerHTML = notesHTML(text).html;
  const head = el("div", null, { class: "preview-head" });
  head.append(el("span", "Write-up, as the browser draws it; the PDF is the reference.", { class: "dim" }), pageToggle());
  wrap.append(head, box);
  return wrap;
}

export function renderJournal(root, listing, { signal, refresh = () => listJournal(signal) } = {}) {
  const asset = assetLoader(signal);
  if (!listing.proofs.length) root.append(el("p", "No saved proofs yet."));
  if (!listing.log?.ok) root.append(el("p", "The contribution log could not be verified.", { role: "status" }));

  for (const proof of listing.proofs) {
    const section = el("section");
    const log = proof.log_entry;
    const [world, name] = proof.quest.split("/");
    section.append(el("h2", name), el("p", `${world} · ${categories[log?.category] ?? "Category unavailable"}`));
    const at = proof.witness_at ?? log?.at;
    section.append(el("p", at ? `${proof.witness_at ? "Server witness" : "Log date"} · ${at}` : "Witness date unavailable."));
    const files = el("div", null, { class: "proof-actions" });
    const status = el("p", "", { role: "status" });

    function fileAction(label, file, play = false) {
      if (!file) return el("span", `${label} unavailable`);
      const action = button(label);
      action.addEventListener("click", async () => {
        action.disabled = true;
        status.textContent = "Loading file…";
        try {
          const url = await asset.load(journalAsset(file.path));
          if (signal?.aborted) return;
          if (play) {
            action.replaceWith(el("video", null, { src: url, controls: "", preload: "metadata", "aria-label": label }));
          } else {
            const download = el("a", `Download ${label}`, { href: url, download: file.path.split("/").at(-1) });
            action.replaceWith(download);
            download.click();
          }
          status.textContent = "";
        } catch (error) {
          if (!signal?.aborted) status.textContent = error.message;
          action.disabled = false;
        }
      });
      return action;
    }

    const verify = button("Verify demo");
    verify.disabled = !proof.files.demo;
    verify.addEventListener("click", async () => {
      verify.disabled = true;
      status.textContent = "Verifying demo…";
      try {
        const current = (await refresh()).proofs.find(item => item.quest === proof.quest);
        if (!signal?.aborted) status.textContent = current?.verified?.demo
          ? "Demo chain, witnesses and contribution log verified."
          : "Demo verification failed.";
      } catch (error) {
        if (!signal?.aborted) status.textContent = error.message;
      } finally {
        verify.disabled = false;
      }
    });
    const view = el("div", null, { class: "journal-view" });
    const read = el("div", null, { class: "proof-actions" });
    read.append(reader("Read the Lean proof", proof.files.proof, asset, view, signal, text => leanBlock(text, `Lean proof of ${name}`)),
      reader("Read the write-up", proof.files.tex, asset, view, signal, writeupView));
    files.append(fileAction("Lean proof", proof.files.proof), fileAction("Write-up PDF", proof.files.pdf),
      fileAction("LaTeX write-up", proof.files.tex), fileAction("Demo", proof.files.demo), verify,
      world === "training" ? link("Open atlas", routeHash("atlas")) :
        link("Show on the map", routeHash("world", { id: world }, new URLSearchParams({ place: name }))));
    section.append(files, read, view);

    const attachments = (proof.attachments ?? []).filter(file => file.path.endsWith(".mp4") || file.path.endsWith("/notes.pdf"));
    if (attachments.length) {
      const list = el("ul");
      let videoNumber = 0;
      for (const file of attachments) {
        const play = file.path.endsWith(".mp4");
        const label = play ? `Video ${++videoNumber}` : "Typeset notes PDF";
        const item = el("li");
        item.append(fileAction(label, file.verified ? file : null, play));
        list.append(item);
      }
      section.append(el("h3", "Attachments"), list);
    }
    section.append(status);
    root.append(section);
  }
}

export async function showJournal(root, { signal } = {}) {
  usePlayStyles();
  root.classList.add("journal-screen");
  root.append(el("p", "Your saved proofs and your scratch work. A proof is saved by a check provider after Lean " +
    "accepts it, with its write-up, its demo and its videos.", { class: "lede" }));
  const saved = el("section", null, { class: "journal-saved" });
  const status = el("p", "Loading journal…", { role: "status" });
  saved.append(el("h2", "Saved proofs"), status);
  root.append(saved, scratchSummary());
  try {
    const listing = await listJournal(signal);
    if (signal?.aborted || !root.isConnected) return;
    renderJournal(saved, listing, { signal });
    status.remove();
  } catch {
    if (signal?.aborted) return;
    status.textContent = "No check provider answered, so there are no saved proofs to show. On the public demo " +
      "site nothing is saved; in your own copy of MathRPG the provider keeps your accepted proofs here.";
    saved.append(link("How the workbench works", routeHash("helpTopic", { topic: "workbench" })));
  }
}
