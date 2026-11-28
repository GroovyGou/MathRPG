"use strict";

const Grammar = (() => {
  const frames = {
    Definition: ["definition", "┌─", "─┐", "D"],
    Lemma: ["lemma", "┌┄", "┄┐", "L"],
    Proposition: ["proposition", "╭─", "─╮", "P"],
    Theorem: ["theorem", "╔═", "═╗", "T"],
    Counterexample: ["counterexample", "┌─╳", "─┐", "X"],
  };
  const meters = { kernel: "▁", audited: "▃", understood: "▅", canonical: "█" };
  const columnWidth = 9;

  const escape = value => String(value).replace(/[&<>"']/g, c => ({
    "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;",
  })[c]);

  const numbered = e => e.number ? `${e.kind} ${e.number}` : e.kind;
  const classical = e => e.axioms.some(name => name.startsWith("Classical."));
  const review = e => `${Object.hasOwn(meters, e.review) ? meters[e.review] + " " : ""}${e.review}`;
  const frame = e => Object.hasOwn(frames, e.kind) ? frames[e.kind] : frames.Definition;

  function district(e) {
    if (e.area === "analysis" || /^(?:Continuous|continuous|intermediate_value_Icc)/.test(e.name))
      return "analysis";
    if (/^(?:IsClosed|IsPreconnected|isPreconnected|TopologicalSpace|Order(?:Closed)?Topology)/.test(e.name))
      return e.name.includes("Order") ? "order-topology" : "topology";
    if (/^(?:DenselyOrdered|DirectedOn|.*LinearOrder|.*PartialOrder|Preorder|le_total)/.test(e.name))
      return "order";
    if (/lattice/i.test(e.name)) return "lattices";
    if (/^Set\./.test(e.name)) return "set-operations";
    if (/^(?:Set|Eq|Iff|CategoryTheory)(?:\.|$)/.test(e.name)) return "sets";
    if (/^(?:Nat|Int|Prime)(?:\.|$)/.test(e.name)) return "number-theory";
    return "stone";
  }

  function cardHeading(e, inlineFrame = true) {
    const [, left, right] = frame(e);
    const heading = `${numbered(e)}${e.title ? ` (${e.title})` : ""} · ${e.name}`;
    return inlineFrame ? `${left} ${heading} ${right}` : heading;
  }

  function card(e, body) {
    // The Proposition card already has a rounded border in CSS.
    const header = escape(cardHeading(e, e.kind !== "Proposition"));
    return `<article class="environment ${frame(e)[0]} ${district(e)}">
      <header class="card-head">
        <h2>${e.kind === "Counterexample" ? header.replace("╳", '<span class="cross">╳</span>') : header}</h2>
        <span class="review">${classical(e) ? '<span title="Uses classical reasoning">◆</span> ' : ""}${escape(review(e))}</span>
      </header>
      ${body}
    </article>`;
  }

  function encounterLink(enc, detail = false, suffix = "") {
    return `<button type="button" class="text-button" data-enc="${escape(enc.id)}">${escape(enc.title)}</button>` +
      (detail ? ` · ${escape(enc.f_says)} near ${escape(enc.x0)}, claimed limit ${escape(enc.L)}` : "") +
      escape(suffix);
  }

  function placeLink(e, opts = {}) {
    const view = opts.view === "paper" ? ' data-view="paper"' : opts.view === "relief" ? ' data-view="relief"' : "";
    return `<button type="button" class="text-button" data-go="${escape(e.name)}"${view}>${escape(opts.label || `${numbered(e)} · ${e.name}`)}</button>`;
  }

  function reliefLines(places, levels) {
    const columnLabel = e => `${frame(e)[3]}${e.number}${classical(e) ? "◆" : ""}`;
    const lines = [];
    const pad = text => text.padEnd(columnWidth);
    for (let rank = levels + 2; rank >= 0; rank--) {
      const cells = places.map(e => {
        if (rank === e.rank + 2) return pad(e.mark || "");
        if (rank === e.rank + 1) return pad(columnLabel(e));
        if (rank > e.rank) return pad("");
        const w = e.usedBy >= 8 ? 6 : e.usedBy >= 3 ? 4 : 3;
        if (rank === e.rank) return pad((e.visited ? "▄".repeat(w) : "╶" + "─".repeat(w - 1)) + "▗");
        return pad(e.visited ? "▒" + "█".repeat(w - 1) + "▓" : "│" + " ".repeat(w - 1) + "│");
      });
      const ruler = rank > levels ? "       " : `r${String(rank).padStart(2)} ┤  `;
      lines.push(ruler + cells.join(""));
    }
    lines.push("       " + "░".repeat(columnWidth * places.length));
    lines.push("       " + "▓".repeat(columnWidth * places.length));
    return lines;
  }

  function relief(places, levels, axioms) {
    const lines = reliefLines(places, levels);
    const chart = lines.map((line, row) => {
      if (row >= lines.length - 2) return `<span class="stone-layer">${escape(line)}</span>`;
      const prefix = escape(line.slice(0, 7));
      return prefix + places.map((e, i) => {
        const start = 7 + i * columnWidth;
        const cell = escape(line.slice(start, start + columnWidth));
        const rank = levels + 2 - row;
        if (rank > e.rank) return cell;
        const faces = cell.replace(/▄+|[▗▓]/g, face =>
          `<span class="${face.startsWith("▄") ? "pillar-top" : "pillar-side"}">${face}</span>`);
        return `<span class="${district(e)} ${frame(e)[0]} pillar">${faces}</span>`;
      }).join("");
    }).join("\n");
    return `<div class="relief-scroll" tabindex="0" aria-label="Rank relief"><pre aria-hidden="true">${chart}</pre></div>
      <p class="dim bedrock">Bedrock · ${escape(axioms.join(" · "))}</p>
      <div class="place-key">${places.map(e => {
        const [, left, right] = frame(e);
        return `<div><span class="marker">${escape(e.mark || "·")}</span>
          <span aria-hidden="true">${left}</span> ${placeLink(e)} <span aria-hidden="true">${right}</span>${e.visited ?
            ` <span class="review">${escape(review(e))}</span>` : ""}</div>`;
      }).join("")}</div>`;
  }

  function paper(places, maxRank, renderCard) {
    const sections = new Map();
    for (const place of places) {
      if (!sections.has(place.rank)) sections.set(place.rank, []);
      sections.get(place.rank).push(place);
    }
    return Array.from(sections, ([rank, entries]) => {
      const size = Math.round(10 * rank / Math.max(1, maxRank));
      return `<section class="paper-section">
        <h2>§${escape(rank)} <span>Rank ${escape(rank)}</span> <span class="rank-bar" aria-hidden="true">${"▮".repeat(size)}${"▯".repeat(10 - size)}</span></h2>
        ${entries.map(renderCard).join("")}
      </section>`;
    }).join("");
  }

  function selfTest(vectors) {
    return vectors.filter(v => {
      if (v.test === "card") {
        return [cardHeading(v.place), `${classical(v.place) ? "◆ " : ""}${review(v.place)}`].join("\n") !== v.text;
      }
      if (v.test === "card-header") {
        return card(v.place, "").match(/<h2>(.*?)<\/h2>/s)?.[1] !== escape(v.text);
      }
      if (v.test === "relief") return reliefLines(v.places, v.levels).map(line => line.trimEnd()).join("\n") !== v.text;
      return true;
    });
  }

  return { card, encounterLink, escape, numbered, paper, placeLink, relief, selfTest };
})();
