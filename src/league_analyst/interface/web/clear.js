// A jungler's first clear: what is usual, why this one went where it did, and the path on the map.

import { h, mmss, s } from "./core.js";
import { createMap } from "./map.js";

export function clearView(clears, game) {
  const points = game.jungle.clear.slice(0, 5).map((step) => [step.x * 100, step.y * 100]);
  const [start] = Object.entries(clears.starts);
  const [lane] = Object.entries(clears.lanes);
  return h(
    "div",
    { class: "split" },
    h(
      "div",
      { class: "stack" },
      h(
        "ol",
        { class: "lessons" },
        [
          start && `${start[1]} of ${clears.games} start at the ${start[0]}.`,
          `${clears.camps.toFixed(1)} camps by the end of the first clear, on average.`,
          clears.level_four && `Level 4 at ${mmss(clears.level_four)}.`,
          clears.first_gank && `The first successful gank comes at ${mmss(clears.first_gank)} on average${lane ? `, most often ${lane[0]}` : ""}.`,
        ].filter(Boolean).map((line) => h("li", {}, line)),
      ),
      h("h3", {}, `${game.jungle.player} on ${game.jungle.champion} against ${game.teams[1]}`),
      h("p", {}, game.why.join(". ") + (game.why.length ? "." : "")),
      h("ol", { class: "lessons" }, game.jungle.moves.slice(0, 6).map((move) => h("li", {}, h("b", {}, mmss(move.clock)), ` ${move.what}${move.place ? `, ${move.place}` : ""}. `, move.reasons.length > 0 && h("span", { class: "soft" }, `Why: ${move.reasons.join(", ")}.`)))),
    ),
    h(
      "figure",
      { style: "margin:0" },
      h("div", { class: "clear-map" }, createMap({ log: [] }, null).node, s(
        "svg",
        { viewBox: "0 0 100 100", role: "img", "aria-label": "Where the jungler was at each full minute" },
        s("path", { d: `M${points.map((p) => p.join(" ")).join("L")}` }),
        ...points.flatMap(([x, y], i) => [s("circle", { cx: x, cy: y, r: 3 }), s("text", { x, y: y + 1.4 }, String(i + 1))]),
      )),
      h("small", {}, "Numbers are full minutes. Riot records positions once a minute, so the way in between is a straight line."),
    ),
  );
}
