export const SOURCE = "rank/contribution-rh.json";
export const SOURCE_URL = new URL(`../../${SOURCE}`, import.meta.url);

const num = n => Number(n ?? 0).toLocaleString("en-US");
const users = n => `${num(n)} user${n === 1 ? "" : "s"}`;
const pct =(a, b) => b ? `${(100 * a / b).toFixed(1)} %` : "-";
const kindText = (k, part) => `definitions ${num(k?.[part]?.definition)}, lemmas ${num(k?.[part]?.lemma)}`;

export function summaryLines(d) {
  const sides = d.sides ?? {};
  const reused = (sides.Mathlib?.in_closure ?? 0) + (sides.Core?.in_closure ?? 0);
  const own = d.own;
  const lb = d.load_bearing;
  const lines = [
    `Contribution report of ${d.tops.join(", ")} (${d.model}): ${num(d.places)} places, the target stands on ${num(d.closure)}.`,
    `  Reused (Mathlib and Core): ${num(reused)} of the closure (${pct(reused, d.closure)}).`,
    `  New (the project's own): ${num(own.working)} of the closure (${pct(own.working, d.closure)}).`,
    `  The project's own places: ${num(own.places)}; working ${num(own.working)} (${pct(own.working, own.places)}), ` +
      `not used by the target ${num(own.unused)}` +
      (own.unused_tops == null ? "." : ` (${num(own.unused_tops)} of them used by nothing).`),
  ];
  if (d.kinds) {
    lines.push(`  New and working: ${kindText(d.kinds, "working")}.`);
    lines.push(`  New, not used by the target: ${kindText(d.kinds, "unused")}.`);
    lines.push(`  Reused: ${kindText(d.kinds, "reused")}.`);
  }
  lines.push(`  Load-bearing new places: ${num(lb.places)} (${num(lb.on_chain)} on the longest chain of ` +
    `${num(d.chain.places)}, ${num(lb.most_used)} most used, ${num(lb.both)} both).`);
  const top = d.most_used.slice(0, 5).map(r => `${r.name ?? "not named"} (${users(r.users)}, rank ${r.rank})`);
  if (top.length) lines.push(`  Most used new places: ${top.join("; ")}.`);
  lines.push("  Type contribution bands or contribution chain for more. Counts only, nothing of the formalisation's code.");
  return lines;
}

export function bandLines(d) {
  const lines = [`New places per rank band (bands of ${d.width}):`, "  band       closure        new  share   unused  load-bearing"];
  for (const r of d.bands) {
    lines.push(`  ${`${r.band[0]}-${r.band[1]}`.padEnd(9)} ${num(r.places).padStart(9)} ${num(r.own).padStart(10)} ` +
      `${(100 * r.share_own).toFixed(1).padStart(5)}% ${num(r.unused).padStart(8)} ${num(r.load_bearing).padStart(13)}`);
  }
  return lines;
}

export function chainLines(d, limit = 12) {
  const rows = [...d.chain.own_places].sort((a, b) => b[3] - a[3] || b[0] - a[0]).slice(0, limit);
  return [`The longest chain has ${num(d.chain.places)} places; ${num(d.chain.own)} are the project's own. Most used of them:`,
    ...rows.map(([rank, name, kind, n]) => `  rank ${String(rank).padStart(3)}  ${users(n).padStart(13)}  ${kind ?? ""}  ${name}`)];
}

export function contributionLines(d, part = null) {
  if (part === "bands") return bandLines(d);
  if (part === "chain") return chainLines(d);
  return summaryLines(d);
}

export async function loadContribution(fetchImpl = globalThis.fetch) {
  const response = await fetchImpl(SOURCE_URL);
  if (!response.ok) throw new Error(`${SOURCE}: ${response.status}`);
  return response.json();
}
