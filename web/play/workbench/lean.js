const keywords = new Set((
  "import namespace open end variable section theorem lemma def abbrev instance axiom opaque " +
  "structure class inductive private protected noncomputable unsafe where by fun let in if then else " +
  "match with do return have show from calc exact apply intro rw simp cases induction constructor"
).split(" "));
const open = "([{⟨⦃";
const close = ")]}⟩⦄";

function commentEnd(text, offset) {
  let depth = 1;
  let i = offset + 2;
  while (i < text.length && depth) {
    const pair = text.slice(i, i + 2);
    if (pair === "/-") depth++;
    if (pair === "-/") depth--;
    i += pair === "/-" || pair === "-/" ? 2 : 1;
  }
  return i;
}

export function scanLean(text) {
  const tokens = [];
  const pairs = new Map();
  const stack = [];
  const pattern = /--[^\n]*|\/-|"|«[^»]*»|[\p{L}\p{M}\p{N}_'][\p{L}\p{M}\p{N}_'.!?]*|[()[\]{}⟨⟩⦃⦄]/gu;
  for (let m; (m = pattern.exec(text));) {
    const start = m.index;
    const word = m[0];
    let kind;
    if (word.startsWith("--")) kind = "comment";
    else if (word === "/-") {
      kind = "comment";
      pattern.lastIndex = commentEnd(text, start);
    } else if (word === '"') {
      kind = "string";
      let i = start + 1;
      while (i < text.length && text[i] !== '"') i += text[i] === "\\" ? 2 : 1;
      pattern.lastIndex = Math.min(i + 1, text.length);
    } else if (word === "sorry") kind = "sorry";
    else if (keywords.has(word)) kind = "keyword";
    else if (open.includes(word)) stack.push(start);
    else if (close.includes(word)) {
      const left = stack.pop();
      if (text[left] === open[close.indexOf(word)]) {
        pairs.set(left, start);
        pairs.set(start, left);
      }
    }
    if (kind) tokens.push({ start, end: pattern.lastIndex, kind });
  }
  return { tokens, pairs };
}

function trivia(text) {
  let end = 0;
  for (const token of scanLean(text).tokens) {
    if (token.kind !== "comment" || text.slice(end, token.start).trim()) return false;
    end = token.end;
  }
  return !text.slice(end).trim();
}

// play-api-1 exposes the exact statement and proof text plus declaration lines.
export function splitSource({ source, statement_lean: statement, proof_lean: proof, line_start, line_end }) {
  if (typeof source !== "string" || !statement || !proof ||
      !Number.isInteger(line_start) || !Number.isInteger(line_end) || line_start < 1 || line_end < line_start) {
    throw new Error("The provider did not supply an editable declaration.");
  }
  const lines = source.split("\n");
  const from = lines.slice(0, line_start - 1).reduce((n, line) => n + line.length + 1, 0);
  const declaration = lines.slice(line_start - 1, line_end).join("\n");
  const statementAt = declaration.indexOf(statement);
  const body = declaration.slice(statementAt + statement.length);
  const matches = [];
  if (line_end <= lines.length && statementAt >= 0) {
    for (let at = body.indexOf(proof); at >= 0; at = body.indexOf(proof, at + 1)) {
      const gap = body.slice(0, at);
      const rest = body.slice(at + proof.length);
      if ((statement.endsWith(":=") ? !gap.trim() : trivia(gap)) &&
          !rest.includes("\n") && trivia(rest)) matches.push(at);
    }
  }
  if (matches.length !== 1) throw new Error("Could not locate the provider’s proof span.");
  const start = from + statementAt + statement.length + matches[0];
  return { before: source.slice(0, start), proof, after: source.slice(start + proof.length) };
}

export function position(text, offset = text.length) {
  const lines = text.slice(0, offset).split("\n");
  return { line: lines.length, column: Array.from(lines.at(-1)).length };
}

// Written from the Unicode character names for the symbols taught in the game.
export const symbols = Object.freeze({
  to: "→", forall: "∀", exists: "∃", R: "ℝ", N: "ℕ", le: "≤", ne: "≠", and: "∧",
  or: "∨", neg: "¬", lam: "λ", "<": "⟨", ">": "⟩", sub: "⊆", in: "∈", circ: "∘", x: "×",
  alpha: "α", beta: "β", gamma: "γ", delta: "δ", epsilon: "ε", zeta: "ζ", eta: "η", theta: "θ",
  iota: "ι", kappa: "κ", lambda: "λ", mu: "μ", nu: "ν", xi: "ξ", omicron: "ο", pi: "π", rho: "ρ",
  sigma: "σ", tau: "τ", upsilon: "υ", phi: "φ", chi: "χ", psi: "ψ", omega: "ω",
  Alpha: "Α", Beta: "Β", Gamma: "Γ", Delta: "Δ", Epsilon: "Ε", Zeta: "Ζ", Eta: "Η", Theta: "Θ",
  Iota: "Ι", Kappa: "Κ", Lambda: "Λ", Mu: "Μ", Nu: "Ν", Xi: "Ξ", Omicron: "Ο", Pi: "Π", Rho: "Ρ",
  Sigma: "Σ", Tau: "Τ", Upsilon: "Υ", Phi: "Φ", Chi: "Χ", Psi: "Ψ", Omega: "Ω",
});

export function abbreviation(text, start, end) {
  if (start !== end) return null;
  const match = /(?<!\\)\\([a-z]+|[<>])$/i.exec(text.slice(0, start));
  return match && Object.hasOwn(symbols, match[1]) ? { start: match.index, text: symbols[match[1]] } : null;
}
