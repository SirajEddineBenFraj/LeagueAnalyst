// The fight lab: two full comps with exact items, levels, health and teleports, on a map you can rearrange.

import { championIcon, choices, h, ROLES, roleIcon, send, SIDES, store, title, toast, thousands } from "./core.js";
import { fightMap, optionList } from "./fightmap.js";
import { count } from "./fx.js";
import { championEntry, itemEntry, pickBox } from "./pick.js";
import { item, loadItems } from "./plan.js";

const SLOTS = 6;
const COMPS = {
  blue: [["Ornn", 0.62, 0.66], ["Vi", 0.6, 0.72], ["Orianna", 0.55, 0.68], ["Jinx", 0.42, 0.62], ["Thresh", 0.57, 0.75]],
  red: [["K'Sante", 0.74, 0.64], ["Xin Zhao", 0.75, 0.7], ["Azir", 0.8, 0.62], ["Kai'Sa", 0.84, 0.7], ["Rell", 0.77, 0.75]],
};
const HOMES = { blue: [0.08, 0.92], red: [0.92, 0.08] };
const lead = (value, format) => (value === 0 ? "even" : `${value > 0 ? "blue" : "red"} +${format(Math.abs(value))}`);
const fresh = () => ({
  side: "blue", clock: 1500,
  fighters: SIDES.flatMap((side) => COMPS[side].map(([champion, x, y], i) => fighter(champion, ROLES[i], side, x, y))),
});

const fighter = (champion, role, side, x, y, more = {}) => ({ champion, role, side, level: 13, health: 1, x, y, items: [], teleports: false, ...more });

/** Older setups had no roles or items. */
function load() {
  const kept = store.get("lab", null);
  if (!kept?.fighters?.length) return null;
  const seen = { blue: 0, red: 0 };
  return { side: kept.side, clock: kept.clock, fighters: kept.fighters.map((f) => ({ ...fighter(f.champion, ROLES[seen[f.side]++ % 5], f.side, f.x, f.y), ...f })) };
}

export function labPage(page, state) {
  if (!state.knowsFights) return void page.replaceChildren(h("div", { class: "empty" }, h("h1", {}, "Can we fight?"), h("p", { class: "soft" }, "The app has to learn from professional fights first. That takes about eight minutes, once."), h("a", { class: "button primary", href: "#/data" }, "Go to Data")));
  const kept = load();
  let setup = kept ?? fresh();
  let known = {}, request = 0, waiting, map;
  const stage = h("div");
  const chance = h("output", { class: "grain" }, "…");
  const verdict = h("p", { class: "verdict" });
  const leads = h("p", { class: "soft" });
  const options = h("div");
  const accuracy = h("p", { class: "small" });
  const comps = Object.fromEntries(SIDES.map((side) => [side, h("section", { class: `comp ${side}`, "aria-label": `${side} team` })]));
  const bar = h("div", { class: "bar-row" });

  function build() {
    map = fightMap(setup.fighters, ask, (chosen) => mark(chosen));
    stage.replaceChildren(map.node);
    for (const side of SIDES) comps[side].replaceChildren(h("header", {}, h("h2", { class: `${side}-ink` }, `${title(side)} team`), h("span", { class: "soft" })), ...setup.fighters.filter((f) => f.side === side).map(row));
    drawBar();
    ask();
  }

  function mark(chosen) {
    map.choose(chosen);
    for (const node of page.querySelectorAll(".fighter")) node.classList.toggle("chosen", node.fighter === chosen);
  }

  function row(f) {
    const node = h("div", { class: "fighter" });
    node.fighter = f;
    node.onpointerenter = () => mark(f);
    const draw = () => {
      const dead = f.health === 0;
      const worth = f.items.reduce((sum, id) => sum + (known[id]?.cost ?? 0), 0);
      node.classList.toggle("dead", dead);
      node.replaceChildren(
        h("button", { class: "face", title: "Change champion", "aria-label": `Change ${f.champion}`, onclick: () => pickChampion(f) }, championIcon(f.champion, { loading: "eager" })),
        h("div", { class: "who" }, h("strong", {}, roleIcon(f.role), f.champion), h("small", {}, `${worth < 1000 ? worth : thousands(worth)} gold in items`)),
        h("select", { "aria-label": `${f.champion}'s level`, onchange: (event) => { f.level = Number(event.target.value); ask(); } }, Array.from({ length: 18 }, (_, i) => h("option", { value: i + 1, selected: i + 1 === f.level }, `Level ${i + 1}`))),
        h(
          "div",
          { class: "slots" },
          f.items.map((id, index) => h("button", { title: `Remove ${known[id]?.name ?? "this item"}`, "aria-label": `Remove ${known[id]?.name ?? "item"}`, onclick: () => { f.items.splice(index, 1); draw(); ask(); } }, item(id))),
          f.items.length < SLOTS && h("button", { class: "add", title: "Add items", "aria-label": `Add items to ${f.champion}`, onclick: () => pickItems(f, draw) }, "+"),
        ),
        h(
          "label",
          { class: "life", title: `${Math.round(f.health * 100)}% health` },
          h("input", { type: "range", min: 0, max: 100, step: 5, value: f.health * 100, "aria-label": `${f.champion}'s health`, oninput: (event) => { const before = f.health; f.health = Number(event.target.value) / 100; if ((before === 0) !== (f.health === 0)) draw(); else event.target.nextSibling.textContent = `${event.target.value}%`; map.refresh(); ask(); } }),
          h("b", {}, dead ? "dead" : `${Math.round(f.health * 100)}%`),
        ),
        h("button", { class: "teleport", "aria-pressed": String(f.teleports), title: "Teleport is ready, with a tower, ward or minion to go to", onclick: () => { f.teleports = !f.teleports; draw(); ask(); } }, "TP ready"),
      );
    };
    node.draw = draw;
    draw();
    return node;
  }

  function pickChampion(f) {
    const taken = new Set(setup.fighters.filter((other) => other !== f).map((other) => other.champion));
    const free = state.champions.filter((c) => !taken.has(c.name));
    pickBox(
      `Champion for ${f.side} ${f.role}`,
      [{ heading: title(f.role), entries: free.filter((c) => c.roles.slice(0, 2).includes(f.role)).map(championEntry) }, { heading: "Everyone else", entries: free.filter((c) => !c.roles.slice(0, 2).includes(f.role)).map(championEntry) }],
      (name) => { f.champion = name; build(); },
    );
  }

  async function pickItems(f, draw) {
    const entries = Object.entries(known);
    const of = (test) => entries.filter(([, each]) => test(each)).sort((a, b) => a[1].name.localeCompare(b[1].name)).map(([id, each]) => itemEntry(id, each));
    const groups = [{ heading: "Finished items", entries: of((i) => i.finished) }, { heading: "Boots", entries: of((i) => i.boots) }, { heading: "Parts and starting items", entries: of((i) => !i.finished && !i.boots) }];
    const redraw = pickBox(`Items for ${f.champion}`, groups, (id) => {
      f.items.push(id);
      draw();
      ask();
      return f.items.length < SLOTS;
    });
    // The box is open already, so nobody waits for this.
    const usual = await send("builds", { champion: f.champion, role: f.role }).then(({ usual: u }) => [...u.cores, ...u.boots, ...u.popular, ...u.slots.flat()].flatMap((choice) => choice.ids), () => []);
    const common = [...new Set(usual)].filter((id) => known[id]).map((id) => itemEntry(id, known[id]));
    if (common.length) groups.unshift({ heading: `Usual on ${f.champion}`, entries: common });
    redraw();
  }

  function drawBar() {
    const minute = h("b", {}, `${Math.round(setup.clock / 60)} min`);
    bar.replaceChildren(
      choices("My side", SIDES.map((side) => [side, `I'm ${side}`]), setup.side, (side) => { setup.side = side; chance.shown = undefined; ask(); }),
      h("label", { class: "minute" }, "Game time", h("input", { type: "range", min: 3, max: 45, value: setup.clock / 60, oninput: (event) => { setup.clock = Number(event.target.value) * 60; minute.textContent = `${event.target.value} min`; ask(); } }), minute),
      h("button", { onclick: (event) => usual(event.currentTarget) }, "Usual items for this minute"),
      h("button", { onclick: loadDraft }, "Load my draft"),
      h("button", { onclick: () => { setup = fresh(); build(); usual(); } }, "Start over"),
    );
  }

  /** Gives everyone what they normally have by now. */
  async function usual(button) {
    if (button) button.disabled = true;
    try {
      const { loadouts } = await send("fight/loadouts", { clock: setup.clock, champions: setup.fighters.map(({ champion, role }) => ({ champion, role })) });
      loadouts.forEach((loadout, i) => Object.assign(setup.fighters[i], { level: loadout.level, items: loadout.items.slice(0, SLOTS) }));
      for (const node of page.querySelectorAll(".fighter")) node.draw();
      ask();
    } catch (error) {
      toast(error.message);
    }
    if (button) button.disabled = false;
  }

  async function loadDraft() {
    const { series, number = 0 } = store.get("series", {});
    const game = series?.games[number];
    if (!game || game.champions.length < 7) return toast("Pick some champions in the draft room first");
    const [blue, red] = game.first_team_side === "blue" ? series.teams : [...series.teams].reverse();
    const view = await send("draft", { champions: game.champions, unavailable: [], teams: { blue: { name: blue.name, players: {} }, red: { name: red.name, players: {} } }, firstPick: game.first_pick ?? "blue" });
    for (const f of setup.fighters) f.champion = view.draft[f.side].picks[f.role] ?? f.champion;
    if (game.champions.length < 20) toast("The draft isn't finished, so only the champions picked so far changed");
    build();
    usual();
  }

  function ask() {
    clearTimeout(waiting);
    const first = request === 0;
    const work = async () => {
      const mine = ++request;
      store.set("lab", setup);
      const fighters = setup.fighters.map(({ champion, side, level, health, x, y, items, teleports }) => ({ champion, side, level, health, x, y, items, teleports }));
      const answer = await send("fight", { side: setup.side, clock: setup.clock, fighters }).catch((error) => ({ error }));
      if (mine !== request) return;
      const { engagement } = answer;
      map.show(engagement);
      if (answer.error) return void (verdict.textContent = answer.error.message);
      leads.textContent = `Items ${lead(answer.itemLead, (v) => `${(v / 1000).toFixed(1)}k gold`)}, levels ${lead(answer.levelLead, String)}`;
      if (!engagement) {
        chance.shown = undefined;
        chance.textContent = "–";
        verdict.textContent = "The teams are too far apart to fight.";
        return options.replaceChildren();
      }
      chance.className = `grain ${setup.side}`;
      count(chance, engagement.chance * 100, (value) => `${Math.round(value)}%`);
      verdict.textContent = `${engagement.verdict}. At best, ${Math.round(engagement.ceiling * 100)}%.`;
      options.replaceChildren(optionList(engagement, (option) => tryOption(option, engagement)));
      accuracy.textContent = `Right about ${Math.round(answer.accuracy * 100)}% of ${answer.fights.toLocaleString("en")} professional fights it had never seen. Items count through their value, and through armor and magic resistance against the other team's kind of damage. A teleport is assumed to take 7 seconds. Abilities, cooldowns, runes and item effects are not part of it.`;
    };
    if (first) work();
    else waiting = setTimeout(work, 50);
  }

  function tryOption(option, engagement) {
    const f = setup.fighters.find((each) => each.champion === option.champion);
    if (option.what.startsWith("Let ")) f.health = 1;
    else [f.x, f.y] = engagement.spot.map((value, i) => value + (f.side === "blue" ? -0.04 : 0.04) * (i ? -1 : 1));
    map.refresh();
    [...page.querySelectorAll(".fighter")].find((node) => node.fighter === f)?.draw();
    mark(f);
    ask();
  }

  page.replaceChildren(
    h(
      "div",
      { class: "page" },
      h("header", {}, h("h1", { class: "big" }, "Can we fight?"), h("p", {}, "Set up both teams the way they are in your game. You get your chance to win the fight, and what would raise it.")),
      bar,
      h("div", { class: "lab" }, comps.blue, h("div", { class: "lab-middle" }, h("div", { class: "odds" }, chance, h("div", {}, verdict, leads)), stage, options, accuracy), comps.red),
    ),
  );
  loadItems().then((items) => {
    known = items;
    build();
    if (!kept) usual();
  });
}

/** A fight from a real game, ready to be changed. */
export function labFrom(game, fight, side) {
  const snapshot = game.timeline.findLast((t) => t.is_reading && t.clock <= fight.clock);
  const roles = Object.fromEntries(SIDES.flatMap((s) => game.draft[s].champions.map((c) => [c.champion, c.role])));
  const order = (f) => ROLES.indexOf(roles[f.champion]);
  const fighters = fight.fighters.map((f) => {
    const [x, y] = f.health ? [f.x, f.y] : HOMES[f.side];
    return fighter(f.champion, roles[f.champion], f.side, x, y, { level: f.level, health: Math.round(f.health * 20) / 20, items: (f.items ?? []).slice() });
  });
  return { side, clock: snapshot.clock, fighters: fighters.sort((a, b) => SIDES.indexOf(a.side) - SIDES.indexOf(b.side) || order(a) - order(b)) };
}
