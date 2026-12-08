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

  function reliefChart(places, levels) {
    const top = Math.max(1, levels, ...places.map(e => e.rank || 0));
    const col = 68, left = 46, head = 46, foot = 22;
    const row = Math.max(7, Math.min(16, 440 / top));
    const width = left + col * places.length + 12, height = head + row * top + foot;
    const y = rank => head + row * (top - rank);
    const step = top > 30 ? 5 : top > 12 ? 2 : 1;
    const grid = [];
    for (let r = 0; r <= top; r += step) {
      grid.push(`<line class="relief-grid" x1="${left}" x2="${width - 6}" y1="${y(r)}" y2="${y(r)}"/>` +
        `<text class="relief-rank" x="${left - 8}" y="${y(r) + 4}" text-anchor="end">r${r}</text>`);
    }
    const centre = i => left + col * i + col / 2;
    const here = places.findIndex(e => e.mark === "@");
    const roads = here < 0 ? [] : places.map((e, i) => e.mark === "▾" || e.mark === "▴" ?
      `<line class="relief-road ${e.mark === "▾" ? "down" : "up"}" x1="${centre(here)}" y1="${y(places[here].rank)}" x2="${centre(i)}" y2="${y(e.rank)}"/>` : "").join("");
    const bars = places.map((e, i) => {
      const w = e.usedBy >= 8 ? 40 : e.usedBy >= 3 ? 30 : 22;
      const x = centre(i) - w / 2, yt = y(e.rank), h = Math.max(2, y(0) - yt);
      const label = `${frame(e)[3]}${e.number}${classical(e) ? "◆" : ""}`;
      const state = [e.visited ? "visited" : "unvisited", e.mark === "@" ? "here" : ""].join(" ").trim();
      return `<g class="relief-bar ${district(e)} ${frame(e)[0]} ${state}" data-go="${escape(e.name)}">` +
        `<title>${escape(`${numbered(e)} · ${e.name} · rank ${e.rank}`)}</title>` +
        `<rect x="${x}" y="${yt}" width="${w}" height="${h}" rx="2"/>` +
        `<text class="relief-label" x="${centre(i)}" y="${yt - 8}" text-anchor="middle">${escape(label)}</text>` +
        (e.mark ? `<text class="relief-mark" x="${centre(i)}" y="${yt - 22}" text-anchor="middle">${escape(e.mark)}</text>` : "") +
        `</g>`;
    }).join("");
    const ground = `<rect class="relief-ground" x="${left}" y="${y(0)}" width="${width - left - 6}" height="${foot - 8}"/>`;
    return `<svg class="relief-chart" width="${width}" height="${height}" viewBox="0 0 ${width} ${height}" role="img"` +
      ` aria-label="Rank relief: ${places.length} places from rank 0 to ${top}">${grid.join("")}${ground}${roads}${bars}</svg>`;
  }

  function relief(places, levels, axioms) {
    return `<div class="relief-scroll" tabindex="0" aria-label="Rank relief">${reliefChart(places, levels)}</div>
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

  return { card, encounterLink, escape, numbered, paper, placeLink, relief, reliefChart, reliefLines, selfTest };
})();
