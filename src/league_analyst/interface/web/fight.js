// Every fight of a reviewed game, and how it stood before it started.

import { choices, h, mmss, percent, SIDES, store } from "./core.js";
import { fightMap, optionList } from "./fightmap.js";
import { exchange, roll } from "./fx.js";
import { labFrom } from "./lab.js";

const other = (side) => (side === "blue" ? "red" : "blue");

/** Every fight of a reviewed game. */
export function fightsView(game, teams, mine, jump) {
  const mySide = SIDES.find((side) => game.draft[side].champions.some((c) => c.champion === mine)) ?? "blue";
  let side = mySide;
  let chosen = game.fights.find((fight) => fight.engagements[side]) ?? game.fights[0];
  const rows = h("div", { class: "dim" });
  const list = h("div", { class: "fight-list" }, choices("Team", SIDES.map((each) => [each, teams[each]]), side, (picked) => { side = picked; draw(); }), rows);
  const detail = h("div", { class: "fight-detail" });

  function draw(way = 1) {
    rows.replaceChildren(
      ...game.fights.map((fight) => {
        const [ours, theirs] = [fight.kills[side], fight.kills[other(side)]];
        return h(
          "button",
          { "aria-pressed": String(fight === chosen), onclick: () => { const down = game.fights.indexOf(fight) > game.fights.indexOf(chosen); chosen = fight; draw(down ? 1 : -1); } },
          h("time", {}, mmss(fight.clock)),
          h("strong", {}, `${ours > theirs ? "Won" : ours < theirs ? "Lost" : "Even"} ${ours}–${theirs}`),
          h("b", {}, percent(fight.chances[side])),
          h("small", {}, fight.place ? `Near ${fight.place}` : "From gold and levels only"),
        );
      }),
    );
    const engagement = chosen.engagements[side];
    const alive = chosen.fighters.filter((fighter) => fighter.health > 0);
    const map = alive.length ? fightMap(alive) : null;
    map?.show(engagement);
    const number = h("output", { class: `grain ${side}` }, percent(chosen.chances[side]));
    exchange(detail, [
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
    ], { side: way, parts: () => [...detail.firstChild.children, detail.lastChild] });
    roll(number, 380);
  }

  draw();
  return { node: h("div", { class: "fights" }, list, detail) };
}
