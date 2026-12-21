// Search for everything, with Ctrl K: champions, teams and pages.

import { championIcon, h, title } from "./core.js";
import { reveal } from "./fx.js";

const MOST = 11;
const PAGES = [
  ["Home", "home"], ["Opponents", "prep"], ["Draft room", "draft"], ["Playbook", "playbook"], ["My team", "team"], ["Matchups", "matchup"], ["Builds", "champion"], ["Tier lists", "tiers"],
  ["Pro games", "pro"], ["Fight lab", "fight"], ["My games", "replays"],
];

export function openPalette(state) {
  if (document.querySelector("dialog.palette")) return;
  let chosen = 0;
  const list = h("ol", { role: "listbox", id: "found" });
  const field = h("input", {
    type: "search", placeholder: "A champion, a matchup like “vi xin”, a team or a page", "aria-label": "Search everything",
    role: "combobox", "aria-controls": "found", "aria-expanded": "true", oninput: draw, onkeydown: move,
  });
  const box = h("dialog", { class: "palette", onclose: () => box.remove(), onclick: (event) => event.target === box && box.close() }, field, list);

  function results() {
    const words = field.value.trim().toLowerCase().split(/\s+/).filter(Boolean);
    const all = words.join(" ");
    if (!all) return PAGES.map(([name, address]) => ({ name, address, note: "Page" }));
    const named = (word) => state.champions.filter((c) => c.name.toLowerCase().replace(/[^a-z ]/g, "").includes(word.replace(/[^a-z]/g, "")) && c.roles.length);
    const found = [];
    if (words.length === 2)
      for (const me of named(words[0]).slice(0, 2))
        for (const them of named(words[1]).slice(0, 2)) {
          const role = me.roles.find((r) => them.roles.includes(r));
          if (role && me !== them)
            found.push({ champion: me.name, name: `${me.name} into ${them.name}`, note: `${title(role)} matchup`, address: `matchup/${role}/${enc(me.name)}/${enc(them.name)}` });
        }
    for (const champion of named(all).slice(0, 5))
      found.push({ champion: champion.name, name: champion.name, note: "Build", address: `champion/${champion.roles[0]}/${enc(champion.name)}` });
    for (const team of state.teams.filter((t) => t.name.toLowerCase().includes(all)).slice(0, 3))
      found.push({ name: team.name, note: "Prepare for them", address: `prep/new/${enc(team.name)}` }, { name: team.name, note: "Pro games", address: `pro/${enc(team.name)}` });
    for (const [name, address] of PAGES) if (name.toLowerCase().includes(all)) found.push({ name, address, note: "Page" });
    return found;
  }

  function draw() {
    const found = results().slice(0, MOST);
    chosen = Math.min(chosen, Math.max(0, found.length - 1));
    list.replaceChildren(
      ...(found.length
        ? found.map((entry, index) =>
            h(
              "li",
              { role: "option", "aria-selected": String(index === chosen), onmouseenter: () => pick(index) },
              h("a", { href: `#/${entry.address}`, onclick: () => box.close(), tabindex: "-1" }, entry.champion && championIcon(entry.champion), entry.name, h("small", {}, entry.note)),
            ),
          )
        : [h("li", { class: "empty" }, "Nothing with this name.")]),
    );
  }

  function pick(index) {
    chosen = index;
    [...list.children].forEach((line, i) => line.setAttribute("aria-selected", String(i === index)));
  }

  function move(event) {
    const last = list.children.length - 1;
    if (event.key === "ArrowDown") pick(chosen >= last ? 0 : chosen + 1);
    else if (event.key === "ArrowUp") pick(chosen <= 0 ? last : chosen - 1);
    else if (event.key === "Enter") list.children[chosen]?.querySelector("a")?.click();
    else return;
    event.preventDefault();
    list.children[chosen]?.scrollIntoView({ block: "nearest" });
  }

  draw();
  document.body.append(box);
  box.showModal();
  reveal(box, { duration: 200 });
}
const enc = encodeURIComponent;
