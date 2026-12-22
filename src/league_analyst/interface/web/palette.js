// Search for everything, with Ctrl K: champions, teams and pages.

import { championIcon, h, openBox, shut, title } from "./core.js";

/** "vi" finds Vi, then Viego, then Anivia. Spaces and marks don't count, so "ksante" finds K'Sante. */
const ranked = (word, list) => {
  const wanted = word.toLowerCase().replace(/[^a-z]/g, "");
  const rank = ({ key }) => (key === wanted ? 0 : key.startsWith(wanted) ? 1 : 2);
  return list.filter(({ key }) => key.includes(wanted)).sort((a, b) => rank(a) - rank(b));
};
import { slideTab, spot } from "./fx.js";

const MOST = 11;
const PAGES = [
  ["Home", "home"], ["Opponents", "prep"], ["Draft room", "draft"], ["Playbook", "playbook"], ["My team", "team"], ["Matchups", "matchup"], ["Builds", "champion"], ["Tier lists", "tiers"],
  ["Pro games", "pro"], ["Fight lab", "fight"], ["My games", "replays"], ["Data and accuracy", "data"],
];

export function openPalette(state) {
  if (document.querySelector("dialog.palette")) return;
  let chosen = 0;
  const list = h("ol", { role: "listbox", id: "found" });
  const field = h("input", {
    type: "search", placeholder: "A champion, a matchup like “vi xin”, a team or a page", "aria-label": "Search everything",
    role: "combobox", "aria-controls": "found", "aria-expanded": "true", oninput: draw, onkeydown: move,
  });
  const box = h("dialog", { class: "palette", onclose: () => box.remove(), onclick: (event) => event.target === box && shut(box) }, field, list);

  function results() {
    const words = field.value.trim().toLowerCase().split(/\s+/).filter(Boolean);
    const all = words.join(" ");
    if (!all) return PAGES.map(([name, address]) => ({ name, address, note: "Page" }));
    const plain = (text) => text.toLowerCase().replace(/[^a-z]/g, "");
    const named = (word) => ranked(word, state.champions.filter((c) => c.roles.length).map((c) => ({ ...c, name: c.name, key: plain(c.name) })));
    const found = [];
    if (words.length === 2)
      for (const me of named(words[0]).slice(0, 3))
        for (const them of named(words[1]).slice(0, 3)) {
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
              h("a", { href: `#/${entry.address}`, onclick: () => shut(box), tabindex: "-1" }, entry.champion && championIcon(entry.champion), entry.name, h("small", {}, entry.note)),
            ),
          )
        : [h("li", { class: "empty" }, "Nothing with this name.")]),
    );
  }

  function pick(index) {
    const lines = [...list.children], before = lines[chosen];
    if (index === chosen || !lines[index]) return;
    chosen = index;
    lines.forEach((line, i) => line.setAttribute("aria-selected", String(i === index)));
    slideTab(list, spot(before), lines[index], 130);
  }

  function move(event) {
    const last = list.children.length - 1;
    if (event.key === "ArrowDown") pick(chosen >= last ? 0 : chosen + 1);
    else if (event.key === "ArrowUp") pick(chosen <= 0 ? last : chosen - 1);
    else if (event.key === "Enter") {
      // Going there first: a link that is gone with its box can't be followed.
      const link = list.children[chosen]?.querySelector("a");
      if (link) location.hash = link.getAttribute("href");
      if (link) shut(box);
    }
    else return;
    event.preventDefault();
    list.children[chosen]?.scrollIntoView({ block: "nearest" });
  }

  draw();
  openBox(box, [...list.children]);
}
const enc = encodeURIComponent;
