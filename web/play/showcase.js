export const isShowcase = () => document.querySelector?.('meta[name="mathrpg-showcase"]')?.content === "1";

export function showcaseTag(needs = "a check provider") {
  const tag = document.createElement("span");
  tag.className = "showcase-tag";
  tag.textContent = "⚠ Demo only";
  tag.title = `Demo only: this needs ${needs}, which the public demo site does not run. Open MathRPG with its check provider to use it.`;
  return tag;
}

export const providerMessage = what =>
  `${what} runs on a check provider, which the public demo site does not run. This is a demo only: open your own copy of MathRPG with its check provider to use it.`;

export function showcasePanel(what, { hint, actions = [] } = {}) {
  const panel = document.createElement("div");
  panel.className = "showcase-panel";
  const title = document.createElement("p");
  title.className = "showcase-panel-title";
  title.textContent = "⚠ Demo only";
  const body = document.createElement("p");
  body.textContent = providerMessage(what);
  panel.append(title, body);
  if (hint) {
    const note = document.createElement("p");
    note.className = "showcase-panel-hint";
    note.textContent = hint;
    panel.append(note);
  }
  if (actions.length) {
    const row = document.createElement("p");
    row.className = "showcase-panel-actions";
    row.append(...actions);
    panel.append(row);
  }
  return panel;
}
