// Fights: how a real one stood before it started, and a map to try your own.

import { api, championField, championIcon, choices, h, mmss, percent, points, s, send, SIDES, store, title } from "./core.js";
import { count, reveal } from "./fx.js";
import { createMap } from "./map.js";

const CLOSE = 0.15;
const other = (side) => (side === "blue" ? "red" : "blue");
const START = {
  blue: [["Ornn", 0.62, 0.66], ["Vi", 0.6, 0.72], ["Orianna", 0.55, 0.68], ["Jinx", 0.42, 0.62], ["Thresh", 0.57, 0.75]],
  red: [["K'Sante", 0.74, 0.64], ["Xin Zhao", 0.75, 0.7], ["Azir", 0.8, 0.62], ["Kai'Sa", 0.84, 0.7], ["Rell", 0.77, 0.75]],
};

/** The map with everyone on it, the circle of the fight, and how long the others need to get there. */
function fightMap(fighters, onDrag, onChoose) {
  const backdrop = createMap({ log: [] }, null);
  const lines = s("svg", { viewBox: "0 0 100 100", "aria-hidden": "true" });
  const node = h("div", { class: "fight-map" }, backdrop.node, lines);
  const icons = new Map();
  const put = (icon, fighter) => {
    icon.style.left = `${fighter.x * 100}%`;
    icon.style.top = `${fighter.y * 100}%`;
    icon.style.opacity = 0.35 + fighter.health * 0.65;
  };

  for (const fighter of fighters) {
    const icon = championIcon(fighter.champion, { class: `champion ${fighter.side}`, loading: "eager", draggable: "false", tabindex: onDrag ? "0" : null });
    put(icon, fighter);
    icons.set(fighter, icon);
    node.append(icon);
    if (!onDrag) continue;
    const move = (x, y) => {
      fighter.x = Math.min(0.98, Math.max(0.02, x));
      fighter.y = Math.min(0.98, Math.max(0.02, y));
      put(icon, fighter);
      onDrag();
    };
    icon.onpointerdown = (event) => {
      event.preventDefault();
      icon.setPointerCapture(event.pointerId);
      icon.focus({ preventScroll: true });
      onChoose(fighter);
    };
    icon.onpointermove = (event) => {
      if (!icon.hasPointerCapture(event.pointerId)) return;
      const box = node.getBoundingClientRect();
      move((event.clientX - box.left) / box.width, (event.clientY - box.top) / box.height);
    };
    icon.onfocus = () => onChoose(fighter);
    icon.onkeydown = (event) => {
      const step = { ArrowLeft: [-0.02, 0], ArrowRight: [0.02, 0], ArrowUp: [0, -0.02], ArrowDown: [0, 0.02] }[event.key];
      if (!step) return;
      event.preventDefault();
      move(fighter.x + step[0], fighter.y + step[1]);
    };
  }

  function show(engagement) {
    if (!engagement) return lines.replaceChildren();
    const [x, y] = engagement.spot.map((value) => value * 100);
    const arrivals = Object.fromEntries(engagement.arrivals.map((arrival) => [arrival.champion, arrival]));
    lines.replaceChildren(
      s("circle", { class: "ring", cx: x, cy: y, r: CLOSE * 100 }),
      ...fighters.flatMap((fighter) => {
        const seconds = arrivals[fighter.champion]?.seconds;
        if (!seconds) return [];
        const [fx, fy] = [fighter.x * 100, fighter.y * 100];
        return [
          s("line", { class: `way ${fighter.side}`, x1: fx, y1: fy, x2: x, y2: y }),
          s("text", { x: (fx * 2 + x) / 3, y: (fy * 2 + y) / 3 }, `${seconds} s`),
        ];
      }),
    );
  }

  return {
    node,
    show,
    refresh: () => icons.forEach((icon, fighter) => put(icon, fighter)),
    choose: (chosen) => icons.forEach((icon, fighter) => icon.classList.toggle("chosen", fighter === chosen)),
  };
}

function optionList(engagement, onTry) {
  if (!engagement.options.length) return h("p", { class: "soft" }, "Nothing you could change here moves the odds by much.");
  return h(
    "div",
    { class: "options dim" },
    engagement.options.slice(0, 5).map((option) => {
      const against = option.what.startsWith("Start before");
      const text = [
        h("strong", {}, option.what),
        h("small", {}, against ? `${option.seconds} seconds away. If they arrive, you are at ${percent(option.chance)}` : `Brings you to ${percent(option.chance)}${option.seconds ? `, in about ${option.seconds} seconds` : ""}`),
        h("b", { class: against ? "down" : "up" }, against ? `−${Math.round(option.gain * 100)}` : points(option.gain, 0)),
      ];
      return onTry && option.champion ? h("button", { onclick: () => onTry(option) }, text) : h("div", {}, text);
    }),
  );
}

/** Every fight of a reviewed game. */
export function fightsView(game, teams, mine, jump) {
  const mySide = SIDES.find((side) => game.draft[side].champions.some((c) => c.champion === mine)) ?? "blue";
  let side = mySide;
  let chosen = game.fights.find((fight) => fight.engagements[side]) ?? game.fights[0];
  const list = h("div", { class: "fight-list dim" });
  const detail = h("div", { class: "fight-detail" });

  function draw() {
    list.replaceChildren(
      choices("Team", SIDES.map((each) => [each, teams[each]]), side, (picked) => { side = picked; draw(); }),
      ...game.fights.map((fight) => {
        const [ours, theirs] = [fight.kills[side], fight.kills[other(side)]];
        return h(
          "button",
          { "aria-pressed": String(fight === chosen), onclick: () => { chosen = fight; draw(); } },
          h("time", {}, mmss(fight.clock)),
          h("strong", {}, `${ours > theirs ? "Won" : ours < theirs ? "Lost" : "Even"} ${ours}–${theirs}`),
          h("b", {}, percent(fight.chances[side])),
          h("small", {}, fight.place ? `Near ${fight.place}` : "From gold and levels only"),
        );
      }),
    );
    const engagement = chosen.engagements[side];
    const map = chosen.fighters.length ? fightMap(chosen.fighters) : null;
    map?.show(engagement);
    const number = h("output", { class: `grain melt ${side}` }, percent(chosen.chances[side]));
    detail.replaceChildren(
      h(
        "div",
        { class: "stack" },
        h("div", { class: "odds" }, number, h("p", {}, `${teams[side]}'s chance to win this fight, seconds before it began`)),
        h("p", { class: "verdict" }, `${chosen.lessons[side]}.`),
        engagement ? h("h2", {}, "What would have helped") : h("p", { class: "soft" }, "The last known positions were more than 20 seconds old, and old positions mislead. So this is judged on gold and levels alone."),
        engagement && optionList(engagement),
        engagement && h("p", { class: "soft" }, `At best, with everyone there and healthy, this was a ${percent(engagement.ceiling)} fight.`),
        h(
          "div",
          { class: "bar-row" },
          h("button", { class: "primary", onclick: () => jump(chosen.clock - 8) }, "Watch this fight"),
          engagement && h("button", { onclick: () => { store.set("lab", labFrom(game, chosen, side)); location.hash = "#/fight"; } }, "Try it differently"),
        ),
      ),
      map?.node ?? h("div"),
    );
    reveal(detail.firstChild, { duration: 240 });
  }

  draw();
  return { node: h("div", { class: "fights" }, list, detail) };
}

function labFrom(game, fight, side) {
  const snapshot = game.timeline.findLast((t) => t.is_reading && t.clock <= fight.clock);
  const levels = snapshot.players.reduce((sum, player) => sum + player.level * (player.side === "blue" ? 1 : -1), 0);
  return { side, clock: snapshot.clock, gold: snapshot.blue.gold - snapshot.red.gold, levels, fighters: fight.fighters };
}

/** A fight you set up yourself. */
export function labPage(page, state) {
  const fresh = () => ({
    side: "blue", clock: 1500, gold: 0, levels: 0,
    fighters: SIDES.flatMap((side) => START[side].map(([champion, x, y]) => ({ champion, side, level: 13, health: 1, x, y }))),
  });
  let setup = store.get("lab", null) ?? fresh();
  let chosen = null, request = 0, waiting, map;
  const stage = h("div");
  const chance = h("output", { class: "grain melt" }, "…");
  const verdict = h("p", { class: "verdict" });
  const options = h("div");
  const selected = h("div");
  const accuracy = h("p", { class: "small" });

  function build() {
    map = fightMap(setup.fighters, ask, choose);
    stage.replaceChildren(map.node);
    choose(setup.fighters.find((fighter) => fighter === chosen) ?? null);
    drawSliders();
    ask();
  }

  function ask() {
    clearTimeout(waiting);
    waiting = setTimeout(async () => {
      const mine = ++request;
      store.set("lab", setup);
      const standoff = { clock: setup.clock, blue_gold_lead: setup.gold, blue_level_lead: setup.levels, fighters: setup.fighters };
      const answer = await send("fight", { side: setup.side, standoff }).catch((error) => ({ error }));
      if (mine !== request) return;
      const { engagement } = answer;
      map.show(engagement);
      if (!engagement) {
        chance.shown = undefined;
        chance.textContent = "–";
        verdict.textContent = answer.error?.message ?? "The teams are too far apart to fight.";
        return options.replaceChildren();
      }
      chance.className = `grain melt ${setup.side}`;
      count(chance, engagement.chance * 100, (value) => `${Math.round(value)}%`);
      verdict.textContent = `${engagement.verdict}. At best this is a ${percent(engagement.ceiling)} fight.`;
      options.replaceChildren(optionList(engagement, (option) => tryOption(option, engagement)));
      accuracy.textContent = `Right about ${percent(answer.accuracy)} of ${answer.fights.toLocaleString("en")} professional fights it had never seen. It knows who can arrive, health, gold, levels and whose half of the map it is. It doesn't know abilities, cooldowns or formation.`;
    }, 60);
  }

  function tryOption(option, engagement) {
    const fighter = setup.fighters.find((each) => each.champion === option.champion);
    if (option.what.startsWith("Let ")) fighter.health = 1;
    else [fighter.x, fighter.y] = engagement.spot.map((value, i) => value + (fighter.side === "blue" ? -0.04 : 0.04) * (i ? -1 : 1));
    map.refresh();
    choose(fighter);
    ask();
  }

  function choose(fighter) {
    chosen = fighter;
    map.choose(fighter);
    if (!fighter) return selected.replaceChildren(h("p", { class: "soft" }, "Drag champions to move them. Press one to change its health or swap it."));
    selected.replaceChildren(
      h("div", { class: "bar-row" }, championIcon(fighter.champion, { width: 48 }), championField("Swap champion", state.champions, fighter.champion, (name) => {
        if (setup.fighters.some((each) => each !== fighter && each.champion === name)) return;
        fighter.champion = name;
        build();
      })),
      slider("Health", fighter.health * 100, 5, 100, 5, (value) => { fighter.health = value / 100; map.refresh(); ask(); }, (value) => `${value}%`),
    );
  }

  const sliders = h("div", { class: "sliders" });
  function slider(label, value, min, max, step, onchange, format) {
    const shown = h("b", {}, format(value));
    return h("label", {}, label, h("input", { type: "range", min, max, step, value, oninput: (event) => { const now = Number(event.target.value); shown.textContent = format(now); onchange(now); } }), shown);
  }
  const lead = (value, unit) => (value === 0 ? "even" : `${value > 0 ? "blue" : "red"} +${unit(Math.abs(value))}`);
  function drawSliders() {
    sliders.replaceChildren(
      slider("Game time", setup.clock / 60, 3, 45, 1, (value) => { setup.clock = value * 60; ask(); }, (value) => `${Math.round(value)} min`),
      slider("Gold lead", setup.gold, -12000, 12000, 500, (value) => { setup.gold = value; ask(); }, (value) => lead(value, (v) => `${(v / 1000).toFixed(1)}k`)),
      slider("Level lead", setup.levels, -10, 10, 1, (value) => { setup.levels = value; ask(); }, (value) => lead(value, String)),
    );
  }

  page.replaceChildren(
    h(
      "div",
      { class: "page" },
      h("header", {}, h("h1", { class: "big melt" }, "Can we fight?"), h("p", {}, "Set up a moment from your game. The odds come from fights in 900 professional games.")),
      h(
        "div",
        { class: "lab" },
        stage,
        h(
          "div",
          { class: "stack" },
          h("div", { class: "bar-row" }, choices("My side", SIDES.map((side) => [side, title(side)]), setup.side, (side) => { setup.side = side; chance.shown = undefined; ask(); }), h("button", { onclick: () => { setup = fresh(); chosen = null; build(); } }, "Start over")),
          h("div", { class: "odds" }, chance, h("div", {}, h("p", {}, "to win it"))),
          verdict,
          options,
          h("div", { class: "tile stack" }, selected, sliders),
          accuracy,
        ),
      ),
    ),
  );
  if (!state.knowsFights) return void page.querySelector(".lab").replaceWith(h("p", { class: "hint" }, "Run “league-analyst learn-fights” once. It collects 900 professional games in about eight minutes."));
  build();
}
