import { el, link } from "./quest.js";
import { isShowcase, showcaseTag } from "./showcase.js";
import { parseRoute, routeHash } from "./routes.js";
import { fillLessonPlace } from "./lessons/place.js";
import { lessons } from "./lessons/steps.js";

const progressKey = "mathrpg:lessons";
const local = () => globalThis.localStorage;
const styles = new URL("./lessons/guide.css", import.meta.url).href;

export const lessonHash = id => routeHash("lesson", { id });
export function guidedHash(hash, id) {
  const route = parseRoute(hash);
  route.query.set("lesson", id);
  return routeHash(route.name, route.args, route.query);
}

export function readProgress(storage = local) {
  let saved;
  try {
    saved = JSON.parse(storage().getItem(progressKey));
  } catch {
    saved = null;
  }
  return lessons.map(({ steps }, index) => {
    const value = saved?.[index];
    return value === "skipped" || Number.isInteger(value) && value >= 0 && value <= steps.length ? value : 0;
  });
}

export function writeProgress(progress, storage = local) {
  try {
    storage().setItem(progressKey, JSON.stringify(progress));
    return true;
  } catch {
    return false;
  }
}

function samePage(actual, hash) {
  const page = parseRoute(hash);
  return actual?.name === page.name &&
    Object.entries(page.args).every(([key, value]) => actual.args[key] === value) &&
    [...page.query].every(([key, value]) => actual.query.get(key) === value);
}

function loadStyle(doc) {
  if (!doc.getElementById("lesson-style")) {
    doc.head.append(el("link", null, { id: "lesson-style", rel: "stylesheet", href: styles }));
  }
}

function reached(scope, action, target) {
  switch (action) {
    case "roam":
      return target?.getAttribute("aria-pressed") === "true";
    case "select":
      return Boolean(scope.querySelector("#selection:not([hidden]) h2"));
    case "prover":
      return scope.querySelector("#enc-form")?.hidden === false &&
        scope.querySelector("#enc-prompt")?.textContent === "Your δ";
    case "firstPlay":
      return scope.querySelector("#enc-log")?.textContent.includes("Play 2/3.");
    case "finishPlay":
      return scope.querySelector("#enc-form")?.hidden &&
        scope.querySelector("#enc-log")?.textContent.includes("You won");
    case "accepted":
      return [...scope.querySelectorAll(".check-verdict dt")].some(label =>
        label.textContent === "Accepted" && label.nextElementSibling?.textContent === "Yes");
    default:
      return false;
  }
}

export function createLessonGuide(panel, screen, navigate, storage = local) {
  loadStyle(document);
  const progress = readProgress(storage);
  let active, route, frame, watcher, controls, pointed;
  let saved = true;
  let encounterStep = 0;

  const entry = id => String(Number(id)) === id ? lessons[id - 1] : undefined;
  function stepIndex() {
    const step = progress[active - 1];
    // The encounter frame starts a new round on reload. Keep the saved checkpoint and
    // guide the player through any rounds needed to reach it in the new frame.
    if (active === "3" && typeof step === "number" && step < entry(active).steps.length) {
      return Math.min(step, encounterStep);
    }
    return step;
  }
  const current = () => entry(active)?.steps[stepIndex()];
  function save(value) {
    progress[active - 1] = value;
    saved = writeProgress(progress, storage);
  }
  function advance() {
    const next = stepIndex() + 1;
    if (active === "3") encounterStep = next;
    if (next > progress[active - 1]) save(next);
    draw();
  }
  function stopWatching() {
    watcher?.disconnect();
    controls?.abort();
    pointed?.removeAttribute("data-lesson-target");
    pointed = null;
  }

  function list(root) {
    const items = el("ol", null, { class: "lesson-list" });
    for (const [index, lesson] of lessons.entries()) {
      const step = progress[index];
      const state = step === lesson.steps.length ? "Done" : step === "skipped" ? "Skipped" : step ? "In progress" : "";
      const item = el("li");
      item.append(link(lesson.title, lessonHash(index + 1)));
      if (state) item.append(el("span", " · " + state));
      if (isShowcase() && lesson.provider) item.append(showcaseTag("a check provider to finish"));
      items.append(item);
    }
    root.append(items);
  }

  function start(id, restart) {
    if (!entry(id)) return null;
    active = id;
    if (restart) save(0);
    const step = current();
    return step ? guidedHash(step.page, id) : null;
  }

  function enter(next) {
    const id = next?.query.get("lesson") ?? (next?.name === "lesson" ? next.args.id : "");
    if (entry(id) && active === id) return arrive(next);
    route = next;
    active = entry(id) ? id : null;
    draw();
  }

  function arrive(next) {
    route = next;
    const step = current();
    if (step?.next && samePage(next, step.next)) advance();
    else draw();
  }

  function frameReady(doc) {
    frame = doc;
    encounterStep = 0;
    draw();
  }

  function draw() {
    stopWatching();
    panel.hidden = !active;
    panel.replaceChildren();
    if (!active) return;
    const lesson = entry(active);
    const step = current();
    const heading = el("strong", lesson.title);
    const actions = el("div", null, { class: "lesson-actions" });
    const restart = link("Restart lesson", lessonHash(active) + "?restart=1");
    actions.append(link("All lessons", "#/lessons"), restart);
    const message = el("p", null, { role: "status" });
    panel.append(heading, message, actions);
    if (!step) {
      message.textContent = progress[active - 1] === "skipped" ? "Lesson skipped." : "Lesson done.";
    } else {
      message.textContent = `Step ${stepIndex() + 1} of ${lesson.steps.length}. ${step.text}`;
      const skip = el("button", "Skip lesson", { type: "button" });
      skip.onclick = () => { save("skipped"); navigate("#/lessons"); };
      actions.append(skip);
      if (!samePage(route, step.page)) {
        actions.prepend(link("Return to this step", guidedHash(step.page, active)));
      } else {
        if (step.label) {
          const destination = link(step.label, guidedHash(step.next, active));
          destination.setAttribute("data-lesson-destination", "");
          actions.prepend(destination);
        }
        watch(step, actions);
      }
    }
    if (!saved) panel.append(el("p", "Lesson progress is available for this visit."));
  }

  function watch(step, actions) {
    const encounter = route.name === "encounter";
    const scope = encounter ? frame?.body : screen;
    if (!scope) return;
    if (encounter) loadStyle(frame);
    controls = new AbortController();
    const { signal } = controls;
    const read = step.action === "read" && el("button", "Continue", { type: "button" });
    const show = read && el("button", "Show target", { type: "button" });
    const useDraft = step.action === "edit" && el("button", "Use current proof", { type: "button" });
    if (read) {
      read.onclick = advance;
      show.onclick = () => pointed?.scrollIntoView({ block: "nearest" });
      actions.prepend(show, read);
    }
    if (useDraft) {
      useDraft.onclick = advance;
      actions.prepend(useDraft);
    }

    const isDraft = target => Boolean(target?.value.trim()) && !/^sorry$/.test(target.value.trim());
    let drag;
    const roaming = () => scope.querySelector('#roam[aria-pressed="true"]');
    const refresh = () => {
      if (active === "2") fillLessonPlace(scope.querySelector("#selection"));
      const area = step.label ? actions : scope;
      let selector = step.target;
      if (step.action === "move" && !roaming()) selector = "#roam";
      if (step.action === "select" && scope.querySelector("#places")?.value) selector = "#inspect";
      const target = [...area.querySelectorAll(selector)].find(node => !node.closest("[hidden]"));
      if (target !== pointed) {
        pointed?.removeAttribute("data-lesson-target");
        target?.setAttribute("data-lesson-target", "");
        pointed = target;
      }
      if (read) read.disabled = show.disabled = !target;
      if (useDraft) useDraft.hidden = !isDraft(target);
      if (reached(scope, step.action, target)) advance();
    };
    watcher = new MutationObserver(refresh);
    watcher.observe(scope, { subtree: true, childList: true, characterData: true, attributes: true,
      attributeFilter: ["aria-pressed", "hidden", "inert"] });
    if (step.action === "select") scope.addEventListener("change", refresh, { signal });
    if (step.next && !step.label) {
      scope.addEventListener("click", event => {
        if (event.target.closest?.("a") !== pointed || pointed?.tagName !== "A" || event.defaultPrevented ||
            event.button !== 0 || event.ctrlKey || event.metaKey || event.altKey || event.shiftKey) return;
        event.preventDefault();
        navigate(guidedHash(step.next, active));
      }, { signal });
    }
    if (step.action === "move" || step.action === "look") {
      scope.addEventListener("keydown", event => {
        if (event.ctrlKey || event.metaKey || event.altKey || event.target.closest("input, select") ||
            !roaming() && step.action === "move") return;
        if (step.action === "move" && /^[wasd]$/i.test(event.key) ||
            step.action === "look" && event.target === pointed && /^Arrow/.test(event.key)) advance();
      }, { signal });
      scope.addEventListener("wheel", event => {
        if (step.action === "move" && event.target === pointed && event.deltaY &&
            roaming()) advance();
      }, { signal, passive: true });
      scope.addEventListener("pointerdown", event => {
        if (event.target === pointed && event.button === 0) drag = event;
      }, { signal });
      scope.addEventListener("pointerup", event => {
        if (step.action === "look" && drag && drag.pointerId === event.pointerId &&
            Math.hypot(drag.clientX - event.clientX, drag.clientY - event.clientY) >= 5) advance();
        drag = null;
      }, { signal });
      scope.addEventListener("pointercancel", () => { drag = null; }, { signal });
    }
    if (useDraft) scope.addEventListener("input", event => {
      if (event.target === pointed && isDraft(pointed)) advance();
    }, { signal });
    refresh();
  }

  return { list, start, enter, arrive, frameReady };
}
