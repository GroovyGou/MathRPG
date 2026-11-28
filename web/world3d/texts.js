const TEXTS = new URL("../texts/", import.meta.url);
const DOCS = new URL("https://leanprover-community.github.io/mathlib4_docs/");
const AXIOMS = new Set(["propext", "Quot.sound", "Classical.choice"]);
const MISSING = "Place texts are unavailable.";
const UNDOCUMENTED = "Mathlib has no description of this place yet";
const ROUND_TRIP_CHECKS = new Map([
  ["syntactic", "syntactic"],
  ["instances", "up to instances"],
  ["reducible", "up to reducible unfolding"],
]);
const encoder = new TextEncoder();
const sentences = new Intl.Segmenter("en", { granularity: "sentence" });

export function shardKey(name) {
  let hash = 0x811c9dc5;
  for (const byte of encoder.encode(name)) hash = Math.imul(hash ^ byte, 0x01000193);
  return (hash >>> 24).toString(16).padStart(2, "0");
}

export function firstSentence(doc) {
  const line = doc?.trim().replace(/\s+/g, " ");
  if (!line) return "";
  const { segment } = sentences.segment(line).containing(0);
  const chars = Array.from(segment.trim());
  return chars.length > 140 ? chars.slice(0, 139).join("") + "…" : chars.join("");
}

export function createTextStore(read = url => fetch(url, { mode: "same-origin", redirect: "error" })) {
  const pending = new Map(), loaded = new Map();
  function load(file) {
    if (!pending.has(file)) {
      const request = Promise.resolve().then(() => read(new URL(file, TEXTS))).then(response =>
        response.ok ? response.json() : null
      ).then(data => {
        if (!data || typeof data !== "object" || Array.isArray(data)) {
          pending.delete(file);
          return null;
        }
        loaded.set(file, data);
        return data;
      }).catch(() => {
        pending.delete(file);
        return null;
      });
      pending.set(file, request);
    }
    return pending.get(file);
  }
  const get = (data, name) => data && Object.hasOwn(data, name) ? data[name] : null;
  return {
    peek(name) {
      return get(loaded.get(shardKey(name) + ".json"), name);
    },
    async open(place) {
      const { name } = place;
      const special = AXIOMS.has(name) || place.role === "bedrock" || place.kind?.toLowerCase() === "bedrock";
      const [kinds, extra, shard] = await Promise.all([
        load("kinds.json"),
        special ? load("axioms.json") : null,
        special ? null : load(shardKey(name) + ".json"),
      ]);
      const kind = AXIOMS.has(name) ? "axiom" : special ? "bedrock" :
        (place.kind || place.role || "").toLowerCase();
      const group = ["inductive", "structure", "class"].includes(kind) ? "structure" :
        /^(top\d*|chain|result|lemma|proposition|counterexample)$/.test(kind) ? "theorem" : kind;
      const kindText = get(kinds, kind) ?? get(kinds, group) ??
        (group === "structure" ? get(kinds, "inductive") : group === "opaque" ? get(kinds, "definition") : null);
      const entry = get(shard, name);
      const authored = special ? get(extra, AXIOMS.has(name) ? name : "bedrock") : null;
      return { entry, kindText, authored, special,
        unavailable: !kinds || (special ? !authored : !entry) };
    },
  };
}

function documentationURL(href, base = DOCS) {
  if (!href) return null;
  try {
    const url = new URL(href, base);
    return url.origin === DOCS.origin && !url.username && !url.password &&
      url.pathname.startsWith(DOCS.pathname) ? url : null;
  } catch {
    return null;
  }
}

function moduleURL(module) {
  if (typeof module !== "string") return null;
  return documentationURL(/^[\w]+(?:\.[\w]+)*$/.test(module) && !module.endsWith(".html") ?
    module.replaceAll(".", "/") + ".html" : module);
}

function element(doc, tag, text) {
  const node = doc.createElement(tag);
  if (text != null) node.textContent = text;
  return node;
}

function link(doc, text, url) {
  const anchor = element(doc, "a", text);
  anchor.href = url.href;
  return anchor;
}

const INLINE = new RegExp([
  // Unsupported forms and math are consumed whole and kept as text.
  /^[ \t]*(?:`{3,}|~{3,})[^\n]*\n[\s\S]*?(?:^[ \t]*(?:`{3,}|~{3,})[^\S\n]*$|(?![\s\S]))/,
  /\\[^\n]|<!--[\s\S]*?-->|<[^<>\n]*>/,
  /\$\$(?:\\.|[\s\S])*?\$\$|\$(?:\\.|[^$\n])+\$/,
  /!\[[^\]\n]*\]\([^\s)]+\)/,
  /(?<!`)(?<ticks>`+)(?<code>[^\n]+?)\k<ticks>(?!`)/,
  /\[(?<label>[^\]\n]+)\]\((?<href>[^\s)]+)\)/,
  /(?<marks>\*\*|__|\*|_)(?<emphasis>[^*_\n]+)\k<marks>/,
].map(pattern => pattern.source).join("|"), "gm");

function appendDocstring(target, text, source) {
  const doc = target.ownerDocument;
  let end = 0;
  for (const match of text.matchAll(INLINE)) {
    const [raw] = match;
    const { ticks, code, label, href, marks, emphasis } = match.groups;
    const url = label && documentationURL(href, source || DOCS);
    target.append(text.slice(end, match.index));
    if (ticks) target.append(element(doc, "code", code));
    else if (url) target.append(link(doc, label, url));
    else if (marks && emphasis.trim() === emphasis &&
      (!marks.startsWith("_") || !/[\p{L}\p{N}]/u.test((text[match.index - 1] || "") + (text[match.index + raw.length] || "")))) {
      target.append(element(doc, marks.length === 2 ? "strong" : "em", emphasis));
    } else target.append(raw);
    end = match.index + raw.length;
  }
  target.append(text.slice(end));
}

function renderCardTexts(target, place, data) {
  const doc = target.ownerDocument;
  const block = (title, credit) => {
    const section = element(doc, "section"), heading = element(doc, "h3", title);
    const source = element(doc, "small", credit);
    source.className = "dim";
    heading.append(" ", source);
    section.append(heading);
    target.append(section);
    return section;
  };
  target.replaceChildren();
  if (data?.kindText || data?.authored) {
    const what = block("What it is", "MathRPG");
    if (data.kindText) what.append(element(doc, "p", data.kindText));
    if (data.authored && data.authored !== data.kindText) what.append(element(doc, "p", data.authored));
  }
  if (data?.entry) {
    const says = block("Mathlib says", "from Mathlib's documentation");
    const source = moduleURL(data.entry.module);
    const body = element(doc, "p");
    body.className = "place-doc";
    if (data.entry.doc?.trim()) appendDocstring(body, data.entry.doc, source);
    else body.textContent = UNDOCUMENTED;
    says.append(body);
    if (source) says.append(link(doc, "source", source));
  }
  const entry = data?.entry;
  const statement = entry?.statement ?? place.statement;
  const { outcome, check, reason } = entry?.roundTrip ?? {};
  const showExplicit = outcome === "explicit" || outcome === "failed";
  const explicit = showExplicit && entry.statementExplicit;
  if (explicit || statement) {
    let label = "printed view (not checked)";
    let note;
    if (outcome === "ok") {
      label = "same as the kernel's statement (checked)";
      note = ROUND_TRIP_CHECKS.get(check);
    } else if (showExplicit) {
      label = outcome === "explicit" ? "explicit form" : "not checked";
      if (!explicit) note = "explicit form too long to show";
      else if (outcome === "explicit") note = "the shorter form could not be checked";
      else note = reason?.trim().replace(/\s+/g, " ");
    }
    const section = block("Statement", "Lean · " + label);
    const printed = element(doc, "pre", explicit || statement);
    if (explicit) {
      printed.style.maxBlockSize = "min(16rem, 40vh)";
      printed.style.maxInlineSize = "100%";
      printed.style.overflow = "auto";
      printed.tabIndex = 0;
    }
    section.append(printed);
    if (note) {
      const line = element(doc, "p"), small = element(doc, "small", note);
      small.className = "dim";
      line.append(small);
      section.append(line);
    }
    if (outcome === "explicit" && explicit && statement) {
      const shorter = element(doc, "details");
      shorter.append(element(doc, "summary", "Show shorter form"), element(doc, "pre", statement));
      section.append(shorter);
    }
  }
  if (data?.unavailable) {
    const note = element(doc, "p", MISSING);
    note.className = "dim";
    note.setAttribute("role", "status");
    target.append(note);
  }
}

const store = createTextStore();

export function hoverText(name, texts = store) {
  return firstSentence(texts.peek(name)?.doc);
}

export async function showPlaceTexts(target, place, texts = store) {
  const data = await texts.open(place);
  renderCardTexts(target, place, data);
}

export async function checkTextVectors(fixture, check) {
  const requests = [];
  const texts = createTextStore(async url => {
    const file = url.pathname.split("/").pop();
    requests.push(file);
    if (file === fixture.offline) throw new TypeError("offline");
    return { ok: Object.hasOwn(fixture.files, file), json: async () => fixture.files[file] };
  });
  const open = async place => {
    const card = document.createElement("div");
    await showPlaceTexts(card, place, texts);
    return card;
  };
  const { ivt, undocumented, axiom, bedrock, unsafe, missing, offline } = fixture.places;
  check(shardKey(ivt.name) === "be" && shardKey("Set.«term_x»") === "84", "UTF-8 shard keys");
  check(hoverText(ivt.name, texts) === "" && requests.length === 0, "cold hover does not load");
  const [card] = await Promise.all([open(ivt), open(ivt)]);
  const heads = [...card.querySelectorAll("h3")].map(h => h.textContent);
  check(heads.join("|") === "What it is MathRPG|Mathlib says from Mathlib's documentation|" +
    "Statement Lean · same as the kernel's statement (checked)",
    "IVT card block order and credits");
  check(card.querySelector("strong")?.textContent === "Intermediate Value Theorem" &&
    card.querySelector("code")?.textContent === "f a ≤ t ≤ f b" &&
    card.querySelector("pre")?.textContent === fixture.files["be.json"][ivt.name].statement &&
    card.querySelector("a")?.getAttribute("href") === new URL("Mathlib/Topology/Order/IntermediateValue.html", DOCS).href,
    "IVT card shows the documentation, statement and module source");
  check(hoverText(ivt.name, texts) === fixture.hover, "warm hover shows the first sentence as plain text");
  check(firstSentence("A first sentence. A second sentence.") === "A first sentence." &&
    firstSentence("α".repeat(141)) === "α".repeat(139) + "…", "hover stops after one sentence and clips to 140 characters");
  await open(ivt);
  check(requests.join("|") === "kinds.json|be.json", "concurrent and repeated opens share static downloads");
  const silent = await open(undocumented);
  check(silent.textContent.includes(UNDOCUMENTED) && silent.querySelector("pre")?.textContent ===
    fixture.files["19.json"][undocumented.name].statement, "undocumented theorem retains its statement");
  check((await open(axiom)).textContent.includes(fixture.files["axioms.json"][axiom.name]) &&
    (await open(bedrock)).textContent.includes(fixture.files["axioms.json"].bedrock), "axiom and bedrock use their authored texts");
  const protectedCard = await open(unsafe);
  const body = protectedCard.querySelector(".place-doc");
  check(!protectedCard.querySelector("script, img") &&
    body.textContent.includes("<script>alert(1)</script>") && body.textContent.includes("$a_b * c$") &&
    body.textContent.includes("[bad](javascript:alert)") && body.textContent.includes("![image](x.png)"),
    "HTML, LaTeX, blocked links and images stay literal");
  check(body.querySelectorAll("a").length === 1 && body.querySelector("a")?.getAttribute("href") ===
    new URL("Mathlib/Topology/Order/IntermediateValue.html#intermediate_value_Icc", DOCS).href &&
    body.querySelector("em")?.textContent === "emphasis", "only documentation links and inline Markdown render");
  check((await open(missing)).textContent.includes(MISSING) &&
    (await open(offline)).querySelector("pre")?.textContent === offline.statement,
    "missing and offline shards leave the card open with a fallback");

  for (const [key, { label, field, note, toggle: showsShorter }] of Object.entries(fixture.statements)) {
    const place = fixture.places[key];
    const rendered = key === "ivt" ? card : await open(place);
    const expected = fixture.files[shardKey(place.name) + ".json"]?.[place.name] ?? place;
    const statement = [...rendered.querySelectorAll("section")].at(-1);
    const printed = statement?.querySelector("pre");
    const toggle = statement?.querySelector("details");
    check(statement?.querySelector("h3")?.textContent === "Statement Lean · " + label,
      key + " statement label");
    check(Boolean(printed) && printed.textContent === expected[field], key + " statement text");
    check(statement?.querySelectorAll("small")[1]?.textContent === note, key + " statement note");
    check(showsShorter ? toggle && !toggle.open &&
      toggle.querySelector("summary")?.textContent === "Show shorter form" &&
      toggle.querySelector("pre")?.textContent === expected.statement : !toggle, key + " shorter-form toggle");
    if (field === "statementExplicit") {
      check(printed?.style.maxBlockSize === "min(16rem, 40vh)" &&
        printed.style.maxInlineSize === "100%" && printed.style.overflow === "auto" &&
        printed.tabIndex === 0, key + " explicit text has a focusable scroll area");
    }
  }
  for (const place of Object.values(fixture.places)) {
    const entry = texts.peek(place.name);
    if (entry?.roundTrip?.outcome !== "ok") {
      check(!/kernel checked/i.test((await open(place)).textContent),
        place.name + " does not claim kernel checking");
    }
  }
}
