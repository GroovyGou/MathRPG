export function buildIndex(nodes) {
  // Use the same format as world/search_index.py for shipped scenes and local JSON.
  return nodes.filter(node => !node.hidden).map(({ name, rank, district, group }) => ({
    name, parts: name.split(/[._]/).filter(Boolean), rank, district: district === undefined ? group ?? null : district,
  }));
}

export function createSearch(index) {
  const entries = index.map(place => ({
    place, name: place.name.toLowerCase(), parts: place.parts.map(part => part.toLowerCase()),
  }));
  return query => {
    const raw = query.trim(), text = raw.toLowerCase();
    if (!text) return [];
    const words = text.split(/\s+/);
    const matches = [];
    for (const { place, name, parts } of entries) {
      if (name === text) matches.push({ place, tier: place.name === raw ? 0 : 1 });
      else if (name.startsWith(text)) matches.push({ place, tier: 2 });
      else if (words.every(word => name.startsWith(word) || parts.some(part => part.startsWith(word))))
        matches.push({ place, tier: 3 });
    }
    matches.sort((a, b) => a.tier - b.tier || b.place.rank - a.place.rank ||
      (a.place.name < b.place.name ? -1 : Number(a.place.name > b.place.name)));
    return matches.slice(0, 20).map(({ place }) => place);
  };
}

export function wireSearch(form, search, openPlace) {
  const input = form.querySelector("input");
  const list = form.querySelector("ul");
  const empty = form.querySelector("output");
  let results = [], active = -1;

  function highlight(index) {
    list.children[active]?.setAttribute("aria-selected", "false");
    active = index;
    const option = list.children[active];
    if (option) {
      option.setAttribute("aria-selected", "true");
      input.setAttribute("aria-activedescendant", option.id);
      option.scrollIntoView({ block: "nearest" });
    } else input.removeAttribute("aria-activedescendant");
  }

  function close() {
    highlight(-1);
    results = [];
    list.hidden = empty.hidden = true;
    input.setAttribute("aria-expanded", "false");
  }

  function choose(index) {
    const place = results[index];
    if (!place) return;
    input.value = place.name;
    close();
    openPlace(place.name, place);
  }

  function show() {
    close();
    results = search(input.value);
    list.replaceChildren(...results.map((place, index) => {
      const option = document.createElement("li");
      option.id = `place-result-${index}`;
      option.setAttribute("role", "option");
      option.setAttribute("aria-selected", "false");
      option.textContent = place.name;
      // A place of the whole-proof layer (full.js) says so: it has no roads on this map.
      if (place.full !== undefined) {
        const note = document.createElement("span");
        note.className = "dim";
        note.textContent = " · whole proof";
        option.append(note);
      }
      option.onmousedown = event => event.preventDefault();
      option.onclick = () => choose(index);
      return option;
    }));
    list.hidden = results.length === 0;
    empty.hidden = !list.hidden || !input.value.trim();
    input.setAttribute("aria-expanded", !list.hidden);
    if (results.length) highlight(0);
  }

  input.addEventListener("input", show);
  input.addEventListener("focus", show);
  input.addEventListener("keydown", event => {
    if (event.isComposing) return;
    if (event.key === "Escape") close();
    else if (event.key === "ArrowDown" || event.key === "ArrowUp") {
      event.preventDefault();
      if (list.hidden) show();
      else highlight((active + (event.key === "ArrowDown" ? 1 : -1) + results.length) % results.length);
    }
  });
  form.addEventListener("submit", event => {
    event.preventDefault();
    choose(active);
  });
  form.addEventListener("focusout", event => {
    if (!form.contains(event.relatedTarget)) close();
  });
}
