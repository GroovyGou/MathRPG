// A browser preview of a mathrpg-scene/1 argument scene (docs/specs/scene-1.md): the same steps that the
// check provider renders with Manim, drawn here as MathML frames with captions. It shows the order, the
// replacements and the highlights before a render; the video itself is still made by Manim.
import { el } from "../quest.js";
import { escapeHTML, mathML } from "./tex.js";

const button = (label, attrs = {}) => el("button", label, { type: "button", ...attrs });

// The expression of a step with the changed or highlighted term marked (first occurrence only).
export function markedTeX(step) {
  const transform = step.transform ?? {};
  const term = transform.kind === "replace" ? transform.to : transform.kind === "highlight" ? transform.term : "";
  if (!term || !step.tex?.includes(term)) return step.tex ?? "";
  const at = step.tex.indexOf(term);
  return `${step.tex.slice(0, at)}\\mrpgmark{${term}}${step.tex.slice(at + term.length)}`;
}

// The TeX commands the provider allows in a scene (world/scenes.py TEX_COMMANDS; world/test_play.py keeps
// the two lists equal) and the same checks as video/render.py validate_argument, so the editor can say
// what Manim would refuse before anything is sent.
export const SCENE_TEX_COMMANDS = new Set(String.raw`
  \textbf \texttt \text \textbackslash \textasciicircum \textasciitilde \textless \textgreater \textbar
  \textbullet \tfrac \frac \sqrt \approx \ge \le \ne \varepsilon \epsilon \delta \mapsto \to \times \cdot
  \forall \exists \in \mid \mathbb \left \right \lvert \rvert \{ \} \$ \& \# \% \_ \, \quad
  \alpha \beta \gamma \zeta \eta \theta \vartheta \iota \kappa \lambda \mu \nu \xi \pi \varpi \rho \sigma
  \tau \upsilon \phi \varphi \chi \psi \omega \Gamma \Delta \Theta \Lambda \Xi \Pi \Sigma \Upsilon \Phi \Psi
  \Omega \pm \mp \div \ast \star \circ \bullet \oplus \otimes \neq \leq \geq \ll \gg \equiv \sim \simeq
  \cong \propto \perp \parallel \subset \subseteq \supset \supseteq \cup \cap \setminus \emptyset \varnothing
  \notin \ni \land \lor \neg \lnot \wedge \vee \implies \iff \Rightarrow \Leftarrow \Leftrightarrow
  \rightarrow \leftarrow \leftrightarrow \longrightarrow \uparrow \downarrow \therefore \because
  \sum \prod \int \iint \oint \lim \limsup \liminf \sup \inf \max \min \sin \cos \tan \cot \sec \csc
  \arcsin \arccos \arctan \sinh \cosh \tanh \log \ln \exp \det \dim \ker \deg \gcd \arg \bmod \pmod
  \infty \partial \nabla \prime \ldots \cdots \vdots \dots \langle \rangle \lfloor \rfloor \lceil \rceil
  \| \ell \hbar \aleph \Re \Im \dfrac \binom \overline \underline \hat \bar \vec \tilde \dot \ddot
  \widehat \widetilde \overbrace \underbrace \mathrm \mathbf \mathcal \mathit \operatorname \boldsymbol
  \; \: \! \qquad`.split(/\s+/).filter(Boolean));
const TEX_TOKEN = /\\(?:[a-zA-Z]+|[^\n])|[\s\S]/g;
const printable = text => !/[\p{C}\p{Zl}\p{Zp}]|[^\P{Zs} ]/u.test(text);

export function checkSceneTeX(value) {
  if (typeof value !== "string" || !value.trim() || value.length > 400) return "write a TeX expression of at most 400 characters";
  if (value.includes("^^") || !printable(value)) return "the expression contains a forbidden character";
  let depth = 0;
  for (const [token] of value.matchAll(TEX_TOKEN)) {
    if (token.startsWith("\\") && !SCENE_TEX_COMMANDS.has(token)) return `${token} is not available in videos`;
    if ("%#&~".includes(token)) return `${token} must be escaped`;
    if (token === "{") depth++;
    if (token === "}" && --depth < 0) break;
  }
  return depth ? "the braces { } do not match" : null;
}

function termProblem(tex, term) {
  const start = tex.indexOf(term);
  if (start < 0 || tex.indexOf(term, start + 1) >= 0) return `“${term}” must occur exactly once`;
  const end = start + term.length;
  for (const part of [tex.slice(0, start), term, tex.slice(end)]) {
    if (part.trim()) {
      const problem = checkSceneTeX(part);
      if (problem) return `“${term}” must be a whole part of the expression, not inside braces (${problem})`;
    }
  }
  for (const match of tex.matchAll(TEX_TOKEN)) {
    const a = match.index, b = a + match[0].length;
    if ((a < start && start < b) || (a < end && end < b)) return `“${term}” cuts a command in half`;
  }
  return null;
}

// The problems Manim's validator would report, one per step at most: [{ step, text }].
export function checkArgument(steps) {
  const problems = [];
  if (!steps.length || steps.length > 20) problems.push({ step: 0, text: "a scene needs 1 to 20 steps" });
  let previous = null;
  steps.forEach((step, i) => {
    const kind = step.transform?.kind;
    let problem = checkSceneTeX(step.tex);
    if (!problem && (typeof step.caption !== "string" || step.caption.length > 240 || !printable(step.caption))) {
      problem = "the caption must be plain text of at most 240 characters";
    }
    if (!problem && kind !== "write" && previous === null) problem = "the first step must write an expression";
    if (!problem && kind === "replace") {
      const { from = "", to = "" } = step.transform;
      problem = checkSceneTeX(from) || checkSceneTeX(to) || termProblem(previous, from);
      if (!problem) {
        const at = previous.indexOf(from);
        if (step.tex !== previous.slice(0, at) + to + previous.slice(at + from.length)) {
          problem = "the expression must be the previous one with the term replaced";
        }
      }
      if (!problem) problem = termProblem(step.tex, to);
    }
    if (!problem && (kind === "highlight" || kind === "pause") && step.tex !== previous) {
      problem = `${kind} keeps the previous expression`;
    }
    if (!problem && kind === "highlight") problem = checkSceneTeX(step.transform.term) || termProblem(step.tex, step.transform.term);
    if (problem) problems.push({ step: i + 1, text: problem });
    previous = step.tex;
  });
  return problems;
}

export function sceneSpec(title, steps) {
  return { spec: "mathrpg-scene/1", kind: "argument", id: "argument", layer: "V0", title,
    seed: "0000000000000000", banner: "picture, not proof", sources: [], steps };
}

export function scenePreview({ title = "My argument" } = {}) {
  const root = el("div", null, { class: "scene-preview" });
  const stage = el("div", null, { class: "scene-stage", role: "img" });
  const banner = el("p", "picture, not proof", { class: "scene-banner" });
  const heading = el("p", title, { class: "scene-title" });
  const formula = el("div", null, { class: "scene-formula" });
  const caption = el("p", "", { class: "scene-caption" });
  stage.append(banner, heading, formula, caption);
  const counter = el("span", "", { class: "scene-counter" });
  const previous = button("◀", { "aria-label": "Previous step" });
  const play = button("Play", { "aria-pressed": "false" });
  const next = button("▶", { "aria-label": "Next step" });
  const controls = el("div", null, { class: "scene-controls" });
  controls.append(previous, play, next, counter);
  root.append(stage, controls);

  let steps = [];
  let index = 0;
  let timer = null;
  const stop = () => {
    if (timer) clearInterval(timer);
    timer = null;
    play.textContent = "Play";
    play.setAttribute("aria-pressed", "false");
  };
  function show(i) {
    index = Math.max(0, Math.min(i, steps.length - 1));
    const step = steps[index];
    if (!step) {
      formula.innerHTML = "";
      caption.textContent = "Add a step with an expression to see the scene.";
      counter.textContent = "";
      stage.setAttribute("aria-label", "Empty scene");
      return;
    }
    const unknown = new Set();
    formula.innerHTML = step.tex ? mathML(markedTeX(step), { display: true, unknown }) :
      `<span class="scene-empty">${escapeHTML("(no expression)")}</span>`;
    formula.dataset.kind = step.transform?.kind ?? "write";
    // restart the entrance animation for each frame
    formula.classList?.remove?.("scene-enter");
    void formula.offsetWidth;
    formula.classList?.add("scene-enter");
    caption.textContent = step.caption || "";
    counter.textContent = `Step ${index + 1} of ${steps.length}`;
    stage.setAttribute("aria-label", `Step ${index + 1}: ${step.tex || "no expression"}. ${step.caption || ""}`);
    previous.disabled = index === 0;
    next.disabled = index === steps.length - 1;
  }
  previous.addEventListener("click", () => { stop(); show(index - 1); });
  next.addEventListener("click", () => { stop(); show(index + 1); });
  play.addEventListener("click", () => {
    if (timer) return stop();
    if (index >= steps.length - 1) show(0);
    play.textContent = "Pause";
    play.setAttribute("aria-pressed", "true");
    timer = setInterval(() => {
      if (!root.isConnected || index >= steps.length - 1) return stop();
      show(index + 1);
    }, 2200);
  });
  return {
    root,
    update(nextSteps, nextTitle = title) {
      steps = nextSteps.filter(step => step.tex || step.caption);
      heading.textContent = nextTitle;
      show(index);
    },
    stop,
  };
}
