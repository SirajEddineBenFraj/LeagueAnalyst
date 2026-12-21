// The map of Summoner's Rift: outlines, towers, champions and kills at any second of the game.

import { championIcon, h } from "./core.js";

const SOURCE = "https://ddragon.leagueoflegends.com/cdn/16.24.1/img/map/map11.png";
const WIDTH = 14820;
const HEIGHT = 14881;
const SIZE = 1024;
const TOWERS = {
  blue: [
    [981, 10441], [1512, 6699], [1169, 4287], [5846, 6396], [5048, 4812], [3651, 3696],
    [10504, 1029], [6919, 1483], [4281, 1253], [1748, 2270], [2177, 1807],
  ],
  red: [
    [4318, 13875], [7943, 13411], [10481, 13650], [8955, 8510], [9767, 10113], [11134, 11207],
    [13866, 4505], [13327, 8226], [13624, 10572], [12611, 13084], [13052, 12612],
  ],
};
const place = (x, y) => `left:${x * 100}%;top:${y * 100}%`;

/** Riot's minimap has pure black walls, so its outlines can be traced directly. */
function drawOutlines(canvas) {
  const image = new Image();
  image.crossOrigin = "anonymous";
  image.onload = () => {
    const paint = canvas.getContext("2d", { willReadFrequently: true });
    paint.filter = "blur(1.6px)";
    paint.drawImage(image, 0, 0, SIZE, SIZE);
    const picture = paint.getImageData(0, 0, SIZE, SIZE);
    const data = picture.data;
    for (let i = 0; i < data.length; i += 4) {
      const [red, green, blue] = [data[i], data[i + 1], data[i + 2]];
      const light = red * 0.3 + green * 0.59 + blue * 0.11;
      const open = Math.min(1, Math.max(0, (light - 28) / 44));
      const edge = 1 - Math.abs(open * 2 - 1);
      const river = Math.min(1, Math.max(0, (blue - red - 70) / 60)) * open;
      data[i] = 13 + open * 8 + edge * 72 - river * 6;
      data[i + 1] = 15 + open * 9 + edge * 80 + river * 12;
      data[i + 2] = 20 + open * 11 + edge * 94 + river * 34;
      data[i + 3] = 255 * Math.min(1, open * 1.2 + edge);
    }
    paint.putImageData(picture, 0, 0);
  };
  image.src = SOURCE;
}

export function createMap(game, mine) {
  const canvas = h("canvas", { width: SIZE, height: SIZE, "aria-hidden": "true" });
  drawOutlines(canvas);
  const falls = game.log.filter((entry) => entry.kind === "tower");
  // A broadcast shows how many towers fell but not which, so none are drawn then.
  const known = falls.every((entry) => entry.x !== null);
  const towers = Object.entries(known ? TOWERS : {}).flatMap(([side, list]) =>
    list.map(([mapX, mapY]) => {
      const [x, y] = [mapX / WIDTH, 1 - mapY / HEIGHT];
      const fall = falls.find((f) => f.side !== side && Math.hypot(f.x - x, f.y - y) < 0.02);
      return { fall: fall?.clock ?? Infinity, node: h("i", { class: `tower ${side}`, style: place(x, y) }) };
    }),
  );
  const champions = new Map();
  const marks = h("div");
  const node = h(
    "div",
    { class: "map", role: "img", "aria-label": "Champions on Summoner's Rift" },
    canvas,
    towers.map((tower) => tower.node),
    marks,
  );

  function champion(name, side) {
    if (!champions.has(name)) {
      const look = `champion ${side}${name === mine ? " mine" : ""}`;
      const icon = championIcon(name, { class: look, loading: "eager" });
      champions.set(name, icon);
      node.append(icon);
    }
    return champions.get(name);
  }

  /** `now` and `next` are the snapshots around this second, and `share` is how far between them. */
  function show(clock, now, next, share) {
    const later = new Map(next.positions.map((position) => [position.champion, position]));
    const seen = new Set();
    for (const from of now.positions) {
      const to = later.get(from.champion) ?? from;
      const icon = champion(from.champion, from.side);
      icon.style.cssText = place(from.x + (to.x - from.x) * share, from.y + (to.y - from.y) * share);
      seen.add(from.champion);
    }
    for (const [name, icon] of champions) icon.hidden = !seen.has(name);
    for (const tower of towers) tower.node.classList.toggle("down", clock >= tower.fall);
    const recent = game.log.filter((e) => e.x !== null && e.clock <= clock && clock - e.clock < 12);
    marks.replaceChildren(
      ...recent.map((e) =>
        h("i", { class: `mark ${e.side}`, style: `${place(e.x, e.y)};opacity:${1 - (clock - e.clock) / 12}` }),
      ),
    );
  }

  return { node, show };
}
