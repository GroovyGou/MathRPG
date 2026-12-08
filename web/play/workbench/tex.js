// A small LaTeX preview written for MathRPG: math becomes MathML, which the browser draws itself, and the
// surrounding text becomes plain HTML. No third-party code and no network. It covers the notes the workbench
// asks for (inline and display math, align, lists, sections, emphasis); anything it does not know is shown
// as source and listed in `unknown`, and "Typeset" (real LaTeX on the check provider) stays the reference.
// Every piece of the source is escaped; only this file's own tags reach the page.

const escapeMap = { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" };
export const escapeHTML = text => String(text).replace(/[&<>"']/g, c => escapeMap[c]);

const greek = {
  alpha: "α", beta: "β", gamma: "γ", delta: "δ", epsilon: "ϵ", varepsilon: "ε", zeta: "ζ", eta: "η",
  theta: "θ", vartheta: "ϑ", iota: "ι", kappa: "κ", lambda: "λ", mu: "μ", nu: "ν", xi: "ξ", pi: "π",
  varpi: "ϖ", rho: "ρ", varrho: "ϱ", sigma: "σ", varsigma: "ς", tau: "τ", upsilon: "υ", phi: "ϕ",
  varphi: "φ", chi: "χ", psi: "ψ", omega: "ω", Gamma: "Γ", Delta: "Δ", Theta: "Θ", Lambda: "Λ", Xi: "Ξ",
  Pi: "Π", Sigma: "Σ", Upsilon: "Υ", Phi: "Φ", Psi: "Ψ", Omega: "Ω",
};
const ordinary = {
  infty: "∞", emptyset: "∅", varnothing: "∅", partial: "∂", nabla: "∇", aleph: "ℵ", ell: "ℓ", hbar: "ℏ",
  top: "⊤", bot: "⊥", prime: "′", Re: "ℜ", Im: "ℑ", wp: "℘", angle: "∠", triangle: "△", square: "□",
};
const operators = {
  to: "→", rightarrow: "→", leftarrow: "←", gets: "←", Rightarrow: "⇒", Leftarrow: "⇐", implies: "⟹",
  impliedby: "⟸", iff: "⟺", Leftrightarrow: "⇔", leftrightarrow: "↔", mapsto: "↦", longrightarrow: "⟶",
  longmapsto: "⟼", hookrightarrow: "↪", uparrow: "↑", downarrow: "↓",
  le: "≤", leq: "≤", ge: "≥", geq: "≥", ne: "≠", neq: "≠", lt: "<", gt: ">", ll: "≪", gg: "≫",
  approx: "≈", equiv: "≡", sim: "∼", simeq: "≃", cong: "≅", propto: "∝", perp: "⊥", parallel: "∥",
  mid: "∣", nmid: "∤", in: "∈", notin: "∉", ni: "∋", subset: "⊂", subseteq: "⊆", supset: "⊃", supseteq: "⊇",
  subsetneq: "⊊", cup: "∪", cap: "∩", setminus: "∖", forall: "∀", exists: "∃", nexists: "∄", neg: "¬",
  lnot: "¬", land: "∧", wedge: "∧", lor: "∨", vee: "∨", pm: "±", mp: "∓", times: "×", div: "÷", cdot: "⋅",
  ast: "∗", star: "⋆", circ: "∘", bullet: "∙", oplus: "⊕", otimes: "⊗", vdash: "⊢", models: "⊨",
  ldots: "…", cdots: "⋯", vdots: "⋮", ddots: "⋱", dots: "…", colon: ":", coloneqq: "≔",
  langle: "⟨", rangle: "⟩", lceil: "⌈", rceil: "⌉", lfloor: "⌊", rfloor: "⌋", lvert: "|", rvert: "|",
  vert: "|", lVert: "‖", rVert: "‖", Vert: "‖", "|": "‖", backslash: "∖",
  "{": "{", "}": "}", "%": "%", "$": "$", "&": "&", "#": "#", "_": "_", ",": "", ";": "", ":": "", "!": "",
};
const functions = new Set(("sin cos tan cot sec csc arcsin arccos arctan sinh cosh tanh log ln lg exp det dim ker " +
  "deg gcd lcm hom arg Pr mod").split(" "));
const limitsLike = new Set("lim liminf limsup sup inf max min".split(" "));
const bigOperators = { sum: "∑", prod: "∏", coprod: "∐", bigcup: "⋃", bigcap: "⋂", bigoplus: "⨁", bigotimes: "⨂",
  int: "∫", iint: "∬", iiint: "∭", oint: "∮" };
const spaces = { ",": "0.1667em", ":": "0.2222em", ";": "0.2778em", " ": "0.25em", quad: "1em", qquad: "2em",
  enspace: "0.5em", thinspace: "0.1667em" };
const accents = { hat: "^", widehat: "^", bar: "¯", overline: "‾", vec: "→", tilde: "~", widetilde: "~",
  dot: "˙", ddot: "¨", check: "ˇ", breve: "˘" };
const ignored = new Set(["big", "Big", "bigg", "Bigg", "bigl", "bigr", "Bigl", "Bigr", "biggl", "biggr",
  "displaystyle", "textstyle", "limits", "nolimits", "left.", "!", "nonumber", "notag"]);

// Mathematical alphanumeric letters; the letterlike holes come first.
const holes = {
  "double-struck": { C: "ℂ", H: "ℍ", N: "ℕ", P: "ℙ", Q: "ℚ", R: "ℝ", Z: "ℤ" },
  script: { B: "ℬ", E: "ℰ", F: "ℱ", H: "ℋ", I: "ℐ", L: "ℒ", M: "ℳ", R: "ℛ", e: "ℯ", g: "ℊ", o: "ℴ" },
  fraktur: { C: "ℭ", H: "ℌ", I: "ℑ", R: "ℜ", Z: "ℨ" },
};
const bases = { bold: [0x1D400, 0x1D41A, 0x1D7CE], "double-struck": [0x1D538, 0x1D552, 0x1D7D8],
  script: [0x1D49C, 0x1D4B6, null], fraktur: [0x1D504, 0x1D51E, null] };
function styled(text, style) {
  const base = bases[style];
  return Array.from(text, c => {
    if (holes[style]?.[c]) return holes[style][c];
    if (!base) return c;
    if (c >= "A" && c <= "Z") return String.fromCodePoint(base[0] + c.charCodeAt(0) - 65);
    if (c >= "a" && c <= "z") return String.fromCodePoint(base[1] + c.charCodeAt(0) - 97);
    if (c >= "0" && c <= "9" && base[2]) return String.fromCodePoint(base[2] + c.charCodeAt(0) - 48);
    return c;
  }).join("");
}

function tokenize(source) {
  const out = [];
  for (let i = 0; i < source.length;) {
    const c = source[i];
    if (c === "\\") {
      const m = /^\\([a-zA-Z]+)|^\\([^a-zA-Z])/s.exec(source.slice(i));
      if (!m) { out.push({ t: "char", v: "\\" }); i++; continue; }
      out.push({ t: "cmd", v: m[1] ?? m[2] });
      i += m[0].length;
      if (m[1]) while (source[i] === " ") i++;
      continue;
    }
    if (/\s/.test(c)) { out.push({ t: "space" }); i++; while (/\s/.test(source[i] ?? "")) i++; continue; }
    const number = /^[0-9]+(?:\.[0-9]+)?/.exec(source.slice(i));
    if (number) { out.push({ t: "num", v: number[0] }); i += number[0].length; continue; }
    if ("{}^_&".includes(c)) { out.push({ t: c }); i++; continue; }
    const ch = String.fromCodePoint(source.codePointAt(i));
    out.push({ t: "char", v: ch });
    i += ch.length;
  }
  return out;
}

const mo = (v, attrs = "") => `<mo${attrs}>${escapeHTML(v)}</mo>`;
const mi = (v, attrs = "") => `<mi${attrs}>${escapeHTML(v)}</mi>`;
const row = items => items.length === 1 ? items[0] : `<mrow>${items.join("")}</mrow>`;

class MathParser {
  constructor(source, unknown) {
    this.tokens = tokenize(source);
    this.i = 0;
    this.unknown = unknown;
    this.display = false;
  }
  peek(skipSpace = true) {
    while (skipSpace && this.tokens[this.i]?.t === "space") this.i++;
    return this.tokens[this.i];
  }
  next() { const token = this.peek(); this.i++; return token; }
  isCmd(token, name) { return token?.t === "cmd" && token.v === name; }

  // A list of atoms up to a stop token (not consumed) or the end.
  expression(stop = () => false) {
    const items = [];
    for (let token = this.peek(); token && !stop(token); token = this.peek()) {
      if (token.t === "}") { this.i++; items.push(this.error("}")); continue; }
      items.push(this.scripts());
    }
    return items;
  }

  scripts() {
    let base = this.atom();
    let sub = null, sup = null;
    for (let token = this.peek(); token && (token.t === "^" || token.t === "_"); token = this.peek()) {
      this.i++;
      const argument = this.argument();
      if (token.t === "^") sup = argument; else sub = argument;
    }
    if (!sub && !sup) return base.html;
    const under = base.limits && this.display;
    if (sub && sup) return under ? `<munderover>${base.html}${sub}${sup}</munderover>` : `<msubsup>${base.html}${sub}${sup}</msubsup>`;
    if (sub) return under ? `<munder>${base.html}${sub}</munder>` : `<msub>${base.html}${sub}</msub>`;
    return under ? `<mover>${base.html}${sup}</mover>` : `<msup>${base.html}${sup}</msup>`;
  }

  group() {   // after "{"
    const items = this.expression(token => token.t === "}");
    if (this.peek()?.t === "}") this.i++;
    return row(items.length ? items : ["<mrow></mrow>"]);
  }

  argument() {
    const token = this.peek();
    if (!token) return "<mrow></mrow>";
    if (token.t === "{") { this.i++; return this.group(); }
    if (token.t === "num" && token.v.length > 1) {
      this.tokens[this.i] = { t: "num", v: token.v.slice(1) };
      return `<mn>${token.v[0]}</mn>`;
    }
    return this.atom().html;
  }

  rawText() {   // the text of a {…} argument, spaces kept
    if (this.peek()?.t !== "{") return this.next()?.v ?? "";
    this.i++;
    let depth = 1, text = "";
    for (let token = this.tokens[this.i]; token; token = this.tokens[++this.i]) {
      if (token.t === "{") depth++;
      if (token.t === "}" && --depth === 0) { this.i++; break; }
      text += token.t === "space" ? " " : token.t === "cmd" ? (operators[token.v] ?? "\\" + token.v) :
        token.v ?? token.t;
    }
    return text;
  }

  optional() {   // [ … ] after \sqrt
    if (this.peek()?.v !== "[") return null;
    this.i++;
    const items = this.expression(token => token.t === "char" && token.v === "]");
    this.i++;
    return row(items);
  }

  delimiter() {
    const token = this.next();
    if (!token) return "";
    if (token.t === "char") return token.v === "." ? "" : token.v;
    if (token.t === "cmd") return operators[token.v] ?? "";
    return "";
  }

  error(text) {
    this.unknown.add(text);
    return `<mtext class="tex-unknown">${escapeHTML(text)}</mtext>`;
  }

  environment() {
    const name = this.rawText();
    if (name === "array") this.rawText();
    const rows = [];
    let cells = [], cell = [];
    const endCell = () => { cells.push(row(cell.length ? cell : ["<mrow></mrow>"])); cell = []; };
    const endRow = () => { endCell(); rows.push(cells); cells = []; };
    for (let token = this.peek(); token; token = this.peek()) {
      if (this.isCmd(token, "end")) { this.i++; this.rawText(); break; }
      if (token.t === "&") { this.i++; endCell(); continue; }
      if (this.isCmd(token, "\\")) { this.i++; endRow(); continue; }
      cell.push(...this.expression(t => t.t === "&" || this.isCmd(t, "\\") || this.isCmd(t, "end")));
    }
    endRow();
    // a trailing \\ leaves an empty last row
    return table(name, rows.filter(r => !(r.length === 1 && r[0] === "<mrow></mrow>")));
  }

  atom() {
    const token = this.next();
    if (!token) return { html: "<mrow></mrow>" };
    if (token.t === "{") return { html: this.group() };
    if (token.t === "num") return { html: `<mn>${token.v}</mn>` };
    if (token.t === "&") return { html: this.error("&") };
    if (token.t === "char") {
      if (/\p{L}/u.test(token.v)) return { html: mi(token.v) };
      if (token.v === "'") return { html: mo("′") };
      if (token.v === "-") return { html: mo("−") };
      return { html: mo(token.v) };
    }
    const name = token.v;
    if (Object.hasOwn(greek, name)) return { html: mi(greek[name]) };
    if (Object.hasOwn(ordinary, name)) return { html: mi(ordinary[name]) };
    if (Object.hasOwn(spaces, name)) return { html: `<mspace width="${spaces[name]}"></mspace>` };
    if (Object.hasOwn(operators, name)) return { html: operators[name] ? mo(operators[name]) : "" };
    if (functions.has(name)) return { html: mi(name) };
    if (limitsLike.has(name)) return { html: `<mo movablelimits="true">${name}</mo>`, limits: true };
    if (Object.hasOwn(bigOperators, name)) {
      const integral = name.endsWith("int");
      return { html: mo(bigOperators[name], integral ? ' largeop="true"' : ' largeop="true" movablelimits="true"'),
        limits: !integral };
    }
    if (ignored.has(name)) return { html: "" };
    switch (name) {
      case "frac": case "dfrac": case "tfrac": case "cfrac":
        return { html: `<mfrac>${this.argument()}${this.argument()}</mfrac>` };
      case "binom": case "dbinom": case "tbinom":
        return { html: `<mrow>${mo("(")}<mfrac linethickness="0">${this.argument()}${this.argument()}</mfrac>${mo(")")}</mrow>` };
      case "sqrt": {
        const index = this.optional();
        const body = this.argument();
        return { html: index ? `<mroot>${body}${index}</mroot>` : `<msqrt>${body}</msqrt>` };
      }
      case "text": case "textrm": case "textit": case "textbf": case "mbox": case "textsf": case "texttt":
        return { html: `<mtext>${escapeHTML(this.rawText())}</mtext>` };
      case "mathrm": case "operatorname": case "mathsf": case "mathtt": case "mathit":
        return { html: mi(this.rawText(), name === "mathit" ? "" : ' mathvariant="normal"'), limits: false };
      case "mathbb": return { html: mi(styled(this.rawText(), "double-struck")) };
      case "mathcal": case "mathscr": return { html: mi(styled(this.rawText(), "script")) };
      case "mathfrak": return { html: mi(styled(this.rawText(), "fraktur")) };
      case "mathbf": case "boldsymbol": case "bm": return { html: mi(styled(this.rawText(), "bold")) };
      case "left": {
        const open = this.delimiter();
        const items = this.expression(t => this.isCmd(t, "right"));
        this.i++;
        const close = this.delimiter();
        return { html: `<mrow>${open ? mo(open, ' stretchy="true"') : ""}${items.join("")}${close ? mo(close, ' stretchy="true"') : ""}</mrow>` };
      }
      case "right": return { html: "" };
      case "bmod": return { html: mo("mod", ' lspace="0.28em" rspace="0.28em"') };
      case "pmod": return { html: `<mrow><mspace width="0.5em"></mspace>${mo("(")}${mo("mod", ' rspace="0.28em"')}${this.argument()}${mo(")")}</mrow>` };
      case "therefore": return { html: mo("∴") };
      case "because": return { html: mo("∵") };
      case "underline": return { html: `<munder>${this.argument()}${mo("_")}</munder>` };
      case "underbrace": return { html: `<munder>${this.argument()}${mo("⏟")}</munder>`, limits: true };
      case "overbrace": return { html: `<mover>${this.argument()}${mo("⏞")}</mover>`, limits: true };
      case "begin": return { html: this.environment() };
      case "\\": return { html: "" };
      case "mrpgmark": return { html: `<mrow class="tex-mark">${this.argument()}</mrow>` };
      default:
        if (Object.hasOwn(accents, name)) return { html: `<mover accent="true">${this.argument()}${mo(accents[name])}</mover>` };
        return { html: this.error("\\" + name) };
    }
  }
}

function table(name, rows) {
  const fences = { pmatrix: ["(", ")"], bmatrix: ["[", "]"], Bmatrix: ["{", "}"], vmatrix: ["|", "|"],
    Vmatrix: ["‖", "‖"], cases: ["{", ""] }[name] ?? ["", ""];
  const aligned = ["aligned", "align", "align*", "alignat", "split", "gathered"].includes(name);
  const body = rows.map(cells => `<mtr>${cells.map((cell, j) => {
    const align = aligned ? (j % 2 ? "left" : "right") : name === "cases" ? "left" : "center";
    return `<mtd columnalign="${align}" style="text-align:${align}">${cell}</mtd>`;
  }).join("")}</mtr>`).join("");
  const grid = `<mtable${aligned ? ' displaystyle="true"' : ""}>${body}</mtable>`;
  return fences[0] || fences[1]
    ? `<mrow>${fences[0] ? mo(fences[0], ' stretchy="true"') : ""}${grid}${fences[1] ? mo(fences[1], ' stretchy="true"') : ""}</mrow>`
    : grid;
}

// One formula as MathML. `unknown` collects what the preview could not draw.
export function mathML(source, { display = false, unknown = new Set() } = {}) {
  const parser = new MathParser(String(source), unknown);
  parser.display = display;
  const items = parser.expression();
  const label = escapeHTML(String(source).trim());
  return `<math${display ? ' display="block"' : ""} aria-label="${label}"><mrow>${items.join("")}</mrow></math>`;
}

// ---------- text: paragraphs, sections, lists, emphasis ----------

function stripComments(source) {
  return source.split("\n").map(line => {
    for (let i = 0; i < line.length; i++) {
      if (line[i] === "\\") { i++; continue; }
      if (line[i] === "%") return line.slice(0, i);
    }
    return line;
  }).join("\n");
}

const textCommands = { textbf: "strong", emph: "em", textit: "em", texttt: "code", underline: "u", textsf: "span",
  textrm: "span", text: "span", mbox: "span" };
const textEscapes = { "%": "%", "$": "$", "&": "&amp;", "#": "#", "_": "_", "{": "{", "}": "}", " ": " ",
  ",": " ", "\\": "<br>", "-": "" };

// Find the matching "}" for an argument that starts at source[at] === "{".
function braced(source, at) {
  if (source[at] !== "{") return null;
  let depth = 0;
  for (let i = at; i < source.length; i++) {
    if (source[i] === "\\") { i++; continue; }
    if (source[i] === "{") depth++;
    if (source[i] === "}" && --depth === 0) return { text: source.slice(at + 1, i), end: i + 1 };
  }
  return { text: source.slice(at + 1), end: source.length };
}

function inline(source, state) {
  let out = "";
  for (let i = 0; i < source.length;) {
    const c = source[i];
    if (c === "") {
      const end = source.indexOf("", i);
      const made = end < 0 ? undefined : state.blocks[Number(source.slice(i + 1, end))];
      if (made === undefined) { i++; continue; }
      out += made;
      i = end + 1;
      continue;
    }
    if (c === "$" || source.startsWith("\\(", i)) {
      const close = c === "$" ? "$" : "\\)";
      const start = i + (c === "$" ? 1 : 2);
      let end = start;
      while (end < source.length && !source.startsWith(close, end)) end += source[end] === "\\" ? 2 : 1;
      if (end >= source.length) { state.unknown.add(c === "$" ? "unclosed $" : "unclosed \\("); out += escapeHTML(source.slice(i)); break; }
      out += mathML(source.slice(start, end), { unknown: state.unknown });
      i = end + close.length;
      continue;
    }
    if (c === "\\") {
      const m = /^\\([a-zA-Z]+)\*?\s*|^\\(.)/s.exec(source.slice(i));
      if (!m) { out += "\\"; i++; continue; }
      i += m[0].length;
      if (m[2] !== undefined) {
        out += Object.hasOwn(textEscapes, m[2]) ? textEscapes[m[2]] : escapeHTML(m[2]);
        continue;
      }
      const name = m[1];
      if (Object.hasOwn(textCommands, name)) {
        const argument = braced(source, i);
        if (argument) {
          const tag = textCommands[name];
          out += `<${tag}>${inline(argument.text, state)}</${tag}>`;
          i = argument.end;
          continue;
        }
      }
      if (name === "LaTeX" || name === "TeX") { out += name; continue; }
      if (name === "ldots" || name === "dots") { out += "…"; continue; }
      if (name === "quad" || name === "qquad") { out += " "; continue; }
      if (["noindent", "medskip", "bigskip", "smallskip", "par", "newline"].includes(name)) {
        out += name === "newline" ? "<br>" : "";
        continue;
      }
      state.unknown.add("\\" + name);
      out += `<code class="tex-unknown">\\${escapeHTML(name)}</code>`;
      continue;
    }
    if (c === "{" || c === "}") { i++; continue; }
    if (c === "~") { out += "&nbsp;"; i++; continue; }
    if (source.startsWith("---", i)) { out += "—"; i += 3; continue; }
    if (source.startsWith("--", i)) { out += "–"; i += 2; continue; }
    if (source.startsWith("``", i)) { out += "“"; i += 2; continue; }
    if (source.startsWith("''", i)) { out += "”"; i += 2; continue; }
    out += escapeHTML(c);
    i++;
  }
  return out;
}

function paragraphs(source, state) {
  return source.split(/\n[ \t]*\n/).map(part => part.trim()).filter(Boolean).map(part => {
    const only = /^(\d+)$/.exec(part);
    if (only) return state.blocks[Number(only[1])];
    return `<p>${inline(part, state)}</p>`;
  }).join("");
}

function block(state, html, standalone = true) {
  state.blocks.push(html);
  if (standalone) state.standalone.add(state.blocks.length - 1);
  return `\n\n${state.blocks.length - 1}\n\n`;
}

// A LaTeX fragment (the notes pane, a write-up body) as HTML with MathML.
export function notesHTML(source) {
  const state = { blocks: [], standalone: new Set(), unknown: new Set() };
  let text = stripComments(String(source).replace(/[]/g, "").replace(/\r\n?/g, "\n"));
  const document = /\\begin\{document\}([\s\S]*?)(\\end\{document\}|$)/.exec(text);
  if (document) text = document[1];
  let equations = 0;
  const display = (tex, env = "", numbered = false) => {
    const inner = /^(align|alignat|gather|multline|eqnarray)/.test(env) ? `\\begin{aligned}${tex}\\end{aligned}` : tex;
    const number = numbered ? `<span class="tex-eqno">(${++equations})</span>` : "";
    return block(state, `<span class="tex-display${numbered ? " numbered" : ""}">${mathML(inner, { display: true, unknown: state.unknown })}${number}</span>`, false);
  };
  // \title, \author, \date and \maketitle: the title block of an article.
  const meta = {};
  text = text.replace(/\\(title|author|date)\{([^{}]*)\}/g, (_, key, value) => { meta[key] = value; return ""; });
  text = text.replace(/\\maketitle\b/, () => block(state, `<header class="tex-title">` +
    (meta.title ? `<h3>${inline(meta.title, state)}</h3>` : "") +
    (meta.author ? `<p>${inline(meta.author, state)}</p>` : "") +
    (meta.date ? `<p>${inline(meta.date, state)}</p>` : "") + "</header>"));
  text = text
    .replace(/\\begin\{(equation|align|alignat|gather|multline|eqnarray|displaymath)(\*?)\}([\s\S]*?)\\end\{\1\2\}/g,
      (_, env, star, tex) => display(tex, env, !star && env !== "displaymath"))
    .replace(/\$\$([\s\S]*?)\$\$/g, (_, tex) => display(tex))
    .replace(/\\\[([\s\S]*?)\\\]/g, (_, tex) => display(tex));
  // Lists, innermost first.
  const list = /\\begin\{(itemize|enumerate)\}((?:(?!\\begin\{(?:itemize|enumerate)\})[\s\S])*?)\\end\{\1\}/;
  for (let m = list.exec(text); m; m = list.exec(text)) {
    const tag = m[1] === "itemize" ? "ul" : "ol";
    const items = m[2].split(/\\item\b\s*/).slice(1).map(item => `<li>${paragraphs(item, state).replace(/^<p>([\s\S]*)<\/p>$/, "$1")}</li>`);
    text = text.slice(0, m.index) + block(state, `<${tag}>${items.join("")}</${tag}>`) + text.slice(m.index + m[0].length);
  }
  // Theorem-like environments and proofs, with amsthm's look: bold label, italic statement, ∎ at the end.
  const envNames = { theorem: "Theorem", lemma: "Lemma", proposition: "Proposition", corollary: "Corollary",
    definition: "Definition", example: "Example", remark: "Remark", conjecture: "Conjecture", claim: "Claim",
    exercise: "Exercise", proof: "Proof" };
  const upright = new Set(["definition", "example", "remark", "exercise", "proof"]);
  const counters = {};
  const theorem = /\\begin\{(theorem|lemma|proposition|corollary|definition|example|remark|conjecture|claim|exercise|proof)\}(?:\[([^\]]*)\])?((?:(?!\\begin\{(?:theorem|lemma|proposition|corollary|definition|example|remark|conjecture|claim|exercise|proof)\})[\s\S])*?)\\end\{\1\}/;
  for (let m = theorem.exec(text); m; m = theorem.exec(text)) {
    const [whole, env, note, body] = m;
    const isProof = env === "proof";
    const label = isProof ? `<em>${escapeHTML(note ?? "Proof")}.</em>` :
      `<strong>${envNames[env]} ${counters[env] = (counters[env] ?? 0) + 1}</strong>${note ? ` (${inline(note, state)})` : ""}<strong>.</strong>`;
    let inner = paragraphs(body, state);
    inner = inner.startsWith("<p>") ? `<p>${label} ${inner.slice(3)}` : `<p>${label}</p>${inner}`;
    if (isProof) {
      inner = inner.endsWith("</p>") ? inner.replace(/<\/p>$/, ' <span class="tex-qed">∎</span></p>')
        : `${inner}<p class="tex-qed-line"><span class="tex-qed">∎</span></p>`;
    }
    const html = `<div class="tex-env ${upright.has(env) ? "upright" : "slanted"}">${inner}</div>`;
    text = text.slice(0, m.index) + block(state, html) + text.slice(m.index + whole.length);
  }
  const numbers = [0, 0];
  text = text.replace(/\\(sub)?(?:sub)?section(\*?)\{([^{}]*)\}/g, (_, sub, star, title) => {
    let number = "";
    if (!star) {
      if (sub) number = `${numbers[0]}.${++numbers[1]}`;
      else { number = String(++numbers[0]); numbers[1] = 0; }
    }
    const tag = sub ? "h5" : "h4";
    return block(state, `<${tag} class="tex-heading">${number ? `<span class="tex-secno">${number}</span>` : ""}${inline(title, state)}</${tag}>`);
  });
  const html = paragraphs(text, state);
  return { html, unknown: [...state.unknown] };
}
