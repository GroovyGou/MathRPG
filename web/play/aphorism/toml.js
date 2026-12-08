export class TomlError extends Error {}

const BARE = /[A-Za-z0-9_-]/;
const ESCAPES = { b: "\b", t: "\t", n: "\n", f: "\f", r: "\r", '"': '"', "\\": "\\" };

export function parse(text) {
  let i = 0;
  const src = text.replace(/\r\n?/g, "\n");
  const root = {};
  let table = root;
  const defined = new Set();
  const fail = message => {
    const line = src.slice(0, i).split("\n").length;
    throw new TomlError(`line ${line}: ${message}`);
  };
  const ws = () => { while (i < src.length && (src[i] === " " || src[i] === "\t")) i++; };
  const comment = () => { if (src[i] === "#") while (i < src.length && src[i] !== "\n") i++; };
  const blank = () => {
    for (;;) {
      ws();
      comment();
      if (src[i] === "\n") { i++; continue; }
      return;
    }
  };
  const lineEnd = () => {
    ws();
    comment();
    if (i < src.length && src[i] !== "\n") fail(`unexpected '${src[i]}'`);
  };

  function basicString() {
    i++;
    let out = "";
    while (i < src.length && src[i] !== '"') {
      if (src[i] === "\n") fail("a string must end on its line");
      if (src[i] === "\\") {
        const e = src[i + 1];
        if (e === "u" || e === "U") {
          const len = e === "u" ? 4 : 8;
          const hex = src.slice(i + 2, i + 2 + len);
          if (!/^[0-9A-Fa-f]+$/.test(hex) || hex.length !== len) fail("bad unicode escape");
          out += String.fromCodePoint(parseInt(hex, 16));
          i += 2 + len;
          continue;
        }
        if (!(e in ESCAPES)) fail(`bad escape '\\${e}'`);
        out += ESCAPES[e];
        i += 2;
        continue;
      }
      out += src[i++];
    }
    if (src[i] !== '"') fail("unterminated string");
    i++;
    return out;
  }

  function literalString() {
    i++;
    const end = src.indexOf("'", i);
    if (end < 0 || src.slice(i, end).includes("\n")) fail("unterminated string");
    const out = src.slice(i, end);
    i = end + 1;
    return out;
  }

  function key() {
    ws();
    if (src[i] === '"') return basicString();
    if (src[i] === "'") return literalString();
    const start = i;
    while (i < src.length && BARE.test(src[i])) i++;
    if (start === i) fail("a key is expected");
    return src.slice(start, i);
  }

  function dottedKey() {
    const parts = [key()];
    ws();
    while (src[i] === ".") {
      i++;
      parts.push(key());
      ws();
    }
    return parts;
  }

  function value() {
    ws();
    const c = src[i];
    if (c === '"') {
      if (src.startsWith('"""', i)) fail("multi-line strings are not supported here");
      return basicString();
    }
    if (c === "'") return literalString();
    if (c === "[") return array();
    if (c === "{") return inlineTable();
    if (src.startsWith("true", i)) { i += 4; return true; }
    if (src.startsWith("false", i)) { i += 5; return false; }
    const m = /^[+-]?(?:inf|nan|(?:0|[1-9](?:_?[0-9])*)(?:\.[0-9](?:_?[0-9])*)?(?:[eE][+-]?[0-9](?:_?[0-9])*)?)/.exec(src.slice(i));
    if (!m || !m[0]) fail("a value is expected");
    i += m[0].length;
    const t = m[0].replace(/_/g, "");
    if (/inf/.test(t)) return t.startsWith("-") ? -Infinity : Infinity;
    if (/nan/.test(t)) return NaN;
    return Number(t);
  }

  function array() {
    i++;
    const out = [];
    for (;;) {
      blank();
      if (src[i] === "]") { i++; return out; }
      out.push(value());
      blank();
      if (src[i] === ",") { i++; continue; }
      if (src[i] === "]") { i++; return out; }
      fail("expected ',' or ']' in an array");
    }
  }

  function inlineTable() {
    i++;
    const out = {};
    ws();
    if (src[i] === "}") { i++; return out; }
    for (;;) {
      const parts = dottedKey();
      if (src[i] !== "=") fail("expected '='");
      i++;
      assign(out, parts, value());
      ws();
      if (src[i] === ",") { i++; continue; }
      if (src[i] === "}") { i++; return out; }
      fail("expected ',' or '}' in an inline table");
    }
  }

  function assign(target, parts, v) {
    let t = target;
    for (const p of parts.slice(0, -1)) {
      if (!(p in t)) t[p] = {};
      if (typeof t[p] !== "object" || Array.isArray(t[p])) fail(`'${p}' is not a table`);
      t = t[p];
    }
    const last = parts[parts.length - 1];
    if (Object.prototype.hasOwnProperty.call(t, last)) fail(`'${parts.join(".")}' is defined twice`);
    t[last] = v;
  }

  while (i < src.length) {
    blank();
    if (i >= src.length) break;
    if (src[i] === "[") {
      if (src[i + 1] === "[") fail("arrays of tables are not supported here");
      i++;
      const parts = dottedKey();
      if (src[i] !== "]") fail("expected ']'");
      i++;
      const name = parts.join(".");
      if (defined.has(name)) fail(`table [${name}] is defined twice`);
      defined.add(name);
      table = root;
      for (const p of parts) {
        if (!(p in table)) table[p] = {};
        if (typeof table[p] !== "object" || Array.isArray(table[p])) fail(`'${p}' is not a table`);
        table = table[p];
      }
      lineEnd();
      continue;
    }
    const parts = dottedKey();
    if (src[i] !== "=") fail("expected '='");
    i++;
    assign(table, parts, value());
    lineEnd();
  }
  return root;
}

const plainKey = k => (/^[A-Za-z0-9_-]+$/.test(k) ? k : JSON.stringify(k));

export function formatValue(v) {
  if (typeof v === "string") return JSON.stringify(v);
  if (typeof v === "number") return Number.isInteger(v) ? String(v) : String(v);
  if (typeof v === "boolean") return v ? "true" : "false";
  if (Array.isArray(v)) return `[${v.map(formatValue).join(", ")}]`;
  if (v && typeof v === "object") return `{ ${Object.entries(v).map(([k, x]) => `${plainKey(k)} = ${formatValue(x)}`).join(", ")} }`;
  throw new TomlError(`cannot write ${String(v)}`);
}

export function stringify(obj, prefix = []) {
  const inline = prefix[prefix.length - 1] === "places";
  const lines = [], tables = [];
  for (const [k, v] of Object.entries(obj)) {
    if (v === undefined || v === null) continue;
    if (!inline && v && typeof v === "object" && !Array.isArray(v)) tables.push([k, v]);
    else lines.push(`${plainKey(k)} = ${formatValue(v)}`);
  }
  const out = lines.length ? [lines.join("\n")] : [];
  for (const [k, v] of tables) {
    const path = [...prefix, k];
    out.push(`[${path.map(plainKey).join(".")}]\n${stringify(v, path)}`.trimEnd());
  }
  return out.join("\n\n") + (prefix.length ? "" : "\n");
}
