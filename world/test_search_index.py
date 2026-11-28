"""Check the index CLI and the browser's search, addresses and place cards with Node."""

import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]
SCENE = {"nodes": [
    {"name": "Set.inter", "rank": 90, "group": "Sets"},
    {"name": "inter_reassoc", "rank": 6},
    {"name": "inter_assoc", "rank": 5},
    {"name": "inter", "rank": 1},
    {"name": "Set.inter_comm", "rank": 90, "group": "Sets"},
    {"name": "Set.inter_assoc", "rank": 90, "group": "Sets"},
    {"name": "Set.«term_x»", "rank": 3, "district": "Sets"},
    {"name": "inter_hidden", "rank": 100, "hidden": True},
    *({"name": f"limit_{i}", "rank": i} for i in range(25)),
], "edges": []}

CARD_DOM = """
    const document = {
      createElement(tag) {
        return {
          tag, ownerDocument: document, children: [], value: "", attributes: new Map(), style: {},
          get textContent() { return this.value + this.children.map(node =>
            typeof node === "string" ? node : node.textContent).join(""); },
          set textContent(value) { this.value = value; this.children = []; },
          set href(value) { this.setAttribute("href", value); },
          append(...nodes) { this.children.push(...nodes); },
          replaceChildren(...nodes) { this.value = ""; this.children = nodes; },
          setAttribute(key, value) { this.attributes.set(key, value); },
          getAttribute(key) { return this.attributes.get(key); },
          querySelectorAll(selector) {
            const selectors = selector.split(",").map(part => part.trim());
            return this.children.filter(node => typeof node !== "string").flatMap(node => [
              ...((selectors.includes(node.tag) || selectors.includes("." + node.className)) ? [node] : []),
              ...node.querySelectorAll(selector),
            ]);
          },
          querySelector(selector) { return this.querySelectorAll(selector)[0] ?? null; },
        };
      },
    };
"""


class SearchIndex(unittest.TestCase):
    def export(self, folder, output_name):
        scene_path = folder / "scene.json"
        scene_path.write_text(json.dumps(SCENE), encoding="utf-8")
        output_path = folder / output_name
        subprocess.run(
            [sys.executable, "-I", "-B", "world/search_index.py", str(scene_path),
             "--out", str(output_path)],
            cwd=ROOT, check=True,
        )
        return output_path.read_bytes()

    def node(self, script, *args):
        version = subprocess.check_output(["node", "--version"], text=True)
        flags = ["--experimental-default-type=module"] if int(version[1:].split(".")[0]) < 22 else []
        # The relief card test runs the page in node:vm and resolves its import("./world3d/texts.js") through
        # importModuleDynamically; Node 24 refuses that callback without this flag (integration, 22.11).
        flags.append("--experimental-vm-modules")
        run = subprocess.run(
            ["node", *flags, "--input-type=module", "-", *args],
            cwd=ROOT, input=script, encoding="utf-8", capture_output=True,
        )
        self.assertEqual(run.returncode, 0, run.stderr or run.stdout)
        sys.stdout.buffer.write((run.stdout.strip() + "\n").encode("utf-8"))  # ✓ marks on any console code page
        sys.stdout.flush()

    def test_cli_is_deterministic_and_splits_names(self):
        with tempfile.TemporaryDirectory(dir=ROOT) as directory:
            folder = Path(directory)
            first = self.export(folder, "first.json")
            self.assertEqual(first, self.export(folder, "second.json"))
        index = json.loads(first)
        self.assertEqual(index[0], {"name": "Set.inter", "parts": ["Set", "inter"],
                                    "rank": 90, "district": "Sets"})
        self.assertEqual(index[3]["district"], None)
        self.assertEqual(index[4]["parts"], ["Set", "inter", "comm"])
        self.assertEqual(index[6]["district"], "Sets")
        self.assertIn("«term_x»".encode(), first)
        self.assertNotIn("inter_hidden", [place["name"] for place in index])

    def test_browser_search_ranks_the_exported_index(self):
        with tempfile.TemporaryDirectory(dir=ROOT) as directory:
            index = self.export(Path(directory), "index.json")
        self.node("""
            import assert from "node:assert/strict";
            import { buildIndex, createSearch } from "./web/world3d/search.js";
            const index = JSON.parse(process.argv[2]), scene = JSON.parse(process.argv[3]);
            assert.deepEqual(buildIndex(scene.nodes), index);
            const names = (query) => createSearch(index)(query).map(place => place.name);
            assert.deepEqual(names("inter"), [
              "inter", "inter_reassoc", "inter_assoc", "Set.inter", "Set.inter_assoc", "Set.inter_comm",
            ]);
            assert.deepEqual(names("COMM set"), ["Set.inter_comm"]);
            assert.deepEqual(names("   "), []);
            assert.deepEqual(names("missing"), []);
            assert.equal(names("limit").length, 20);
            assert.equal(names("limit")[0], "limit_24");
            assert.equal(names("limit").at(-1), "limit_5");
            console.log("Search ranking, index parity, multi-part matching and 20-result cap passed.");
        """, index.decode(), json.dumps(SCENE))

    def test_world3d_address_vectors(self):
        self.node("""
            import assert from "node:assert/strict";
            import { readFileSync } from "node:fs";
            import { checkPlaceVectors } from "./web/world3d/renderer.js";
            import { World } from "./web/world3d/scene.js";
            const { cases } = JSON.parse(readFileSync("web/world3d/test_vectors_world3d.json", "utf8"));
            let count = 0;
            for (const { scene, addresses } of cases) {
              if (!addresses) continue;
              const html = readFileSync(`topology/${scene}-world-3d.html`, "utf8");
              const world = new World(JSON.parse(html.match(/^const S = (.+);$/m)[1]));
              checkPlaceVectors(world, addresses, (condition, description) => {
                assert.ok(condition, description);
                count++;
              });
            }
            assert.ok(count > 0);
            console.log(`World3d address and search self-test passed (${count} checks).`);
        """)

    def test_place_text_vectors(self):
        self.node(CARD_DOM + """
            import assert from "node:assert/strict";
            import { readFileSync } from "node:fs";
            import { checkTextVectors } from "./web/world3d/texts.js";
            globalThis.document = document;
            const { placeTexts } = JSON.parse(readFileSync("web/world3d/test_vectors_world3d.json", "utf8"));
            let count = 0;
            await checkTextVectors(placeTexts, (condition, description) => {
              assert.ok(condition, description);
              count++;
            });
            const size = Buffer.byteLength(JSON.stringify(placeTexts.files["be.json"]));
            console.log(`Place text self-test passed (${count} checks, IVT fixture shard ${size} bytes).`);
        """)

    def test_search_keyboard_opens_the_highlighted_result(self):
        self.node("""
            import assert from "node:assert/strict";
            import { wireSearch } from "./web/world3d/search.js";
            const element = () => ({
              children: [], attributes: new Map(), events: {},
              setAttribute(key, value) { this.attributes.set(key, String(value)); },
              removeAttribute(key) { this.attributes.delete(key); },
              addEventListener(key, callback) { this.events[key] = callback; },
              replaceChildren(...children) { this.children = children; },
              scrollIntoView() {},
            });
            const input = element(), ul = element(), output = element(), form = element();
            form.querySelector = tag => ({ input, ul, output })[tag];
            globalThis.document = { createElement: element };
            const opened = [];
            wireSearch(form, () => [{ name: "Set.inter" }, { name: "Set.union" }], name => opened.push(name));
            input.value = "Set";
            input.events.input();
            assert.equal(input.attributes.get("aria-activedescendant"), "place-result-0");
            const key = key => input.events.keydown({ key, preventDefault() {} });
            key("ArrowDown");
            assert.equal(input.attributes.get("aria-activedescendant"), "place-result-1");
            key("ArrowUp");
            assert.equal(input.attributes.get("aria-activedescendant"), "place-result-0");
            key("ArrowDown");
            form.events.submit({ preventDefault() {} });
            assert.deepEqual(opened, ["Set.union"]);
            assert.equal(input.value, "Set.union");
            assert.equal(input.attributes.get("aria-expanded"), "false");
            console.log("Search keyboard navigation and form submission passed.");
        """)

    def test_relief_hash_opens_exact_place_and_preserves_self_tests(self):
        self.node("""
            import assert from "node:assert/strict";
            import { readFileSync } from "node:fs";
            import { createContext, runInContext } from "node:vm";
            const read = path => readFileSync(path, "utf8");
            const elements = new Map(), events = new Map();
            const element = id => {
              if (!elements.has(id)) {
                const classes = new Set();
                elements.set(id, {
                  classList: {
                    toggle(key, enabled) { if (enabled) classes.add(key); else classes.delete(key); },
                    contains(key) { return classes.has(key); },
                  },
                  addEventListener() {},
                  setAttribute() {},
                });
              }
              return elements.get(id);
            };
            const name = "isPreconnected_Icc", location = { hash: "#p=" + name };
            const context = createContext({
              document: { getElementById: element, addEventListener() {} },
              location, URLSearchParams,
              addEventListener: (name, listener) => events.set(name, listener),
            });
            context.window = context;
            runInContext(read("web/data.js"), context);
            runInContext(read("web/grammar.js"), context);
            runInContext(read("web/index.html").match(/<script>([\\s\\S]+)<\\/script>/)[1], context);
            assert.equal(context.MATHRPG_SELFTEST.length, 0);
            assert.match(element("inspect").innerHTML, /isPreconnected_Icc/);
            assert.match(element("inspect").innerHTML, /Statement .*Lean · printed view \\(not checked\\)/);
            assert.doesNotMatch(element("inspect").innerHTML, /kernel checked/i);
            assert.ok(element("inspect").innerHTML.includes("Place texts are unavailable."));
            location.hash = "#p=isPreconnected_icc";
            events.get("hashchange")();
            assert.equal(element("address-note").textContent, "no place with this name in this world");
            assert.ok(element("inspect").innerHTML.includes(context.MATHRPG.root));
            location.hash = "#p=" + name;
            events.get("hashchange")();
            assert.match(element("inspect").innerHTML, /isPreconnected_Icc/);
            assert.equal(element("address-note").textContent, "");
            console.log("Relief startup and hash changes passed. " + element("laws").textContent);
        """)

    def test_relief_loads_the_shared_card_blocks(self):
        self.node(CARD_DOM + """
            import assert from "node:assert/strict";
            import { readFileSync } from "node:fs";
            import { createContext, runInContext } from "node:vm";
            import * as texts from "./web/world3d/texts.js";
            const read = file => readFileSync(file, "utf8");
            const { placeTexts } = JSON.parse(read("web/world3d/test_vectors_world3d.json"));
            const files = [];
            globalThis.fetch = async (url, options) => {
              assert.equal(options.mode, "same-origin");
              assert.equal(options.redirect, "error");
              assert.match(url.pathname, /\\/web\\/texts\\/[^/]+$/);
              const file = url.pathname.split("/").pop();
              files.push(file);
              return { ok: true, json: async () => placeTexts.files[file] };
            };
            const elements = new Map();
            const card = document.createElement("div");
            const context = createContext({
              document: {
                getElementById(id) {
                  if (!elements.has(id)) elements.set(id, {
                    classList: { toggle() {}, contains() { return false; } },
                    addEventListener() {}, setAttribute() {},
                    querySelector(selector) {
                      return selector === ".place-texts" ? card : null;
                    },
                  });
                  return elements.get(id);
                },
                addEventListener() {},
              },
              location: { hash: "#p=intermediate_value_Icc", protocol: "https:" },
              URLSearchParams, addEventListener() {},
            });
            context.window = context;
            runInContext(read("web/data.js"), context);
            runInContext(read("web/grammar.js"), context);
            const page = read("web/index.html").match(/<script>([\\s\\S]+)<\\/script>/)[1];
            runInContext(page, context, {
              importModuleDynamically(path) {
                assert.equal(path, "./world3d/texts.js");
                return texts;
              },
            });
            await new Promise(resolve => setImmediate(resolve));
            assert.deepEqual(files, ["kinds.json", "be.json"]);
            assert.deepEqual(card.querySelectorAll("h3").map(h => h.textContent), [
              "What it is MathRPG", "Mathlib says from Mathlib's documentation",
              "Statement Lean · same as the kernel's statement (checked)",
            ]);
            assert.equal(card.querySelector("code").textContent, "f a ≤ t ≤ f b");
            assert.equal(card.querySelectorAll("small").at(-1).textContent, "syntactic");
            console.log("Relief loaded all three shared card blocks from the fixture shard.");
        """)


if __name__ == "__main__":
    unittest.main()
