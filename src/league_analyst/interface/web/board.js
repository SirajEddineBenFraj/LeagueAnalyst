// The two rows of champion cards with the banner between them. Used live and for finished games.

import { art, h, ROLES, roleIcon, s, percent, points, TALL } from "./core.js";

/** Pressing a card opens what `onOpen` shows. Without it, the card only shows. */
export function card({ side, role, player, champion, number, change, note, active, mine, chosen, onOpen }) {
  const press = champion && onOpen;
  return h(
    press ? "button" : "div",
    {
      class: `card ${side}${active ? " active" : ""}${mine ? " mine" : ""}${champion ? " press" : " open"}`,
      onclick: press && onOpen, "aria-expanded": press ? String(Boolean(chosen)) : null, "data-champion": champion,
    },
    champion && art(champion, side, { shape: TALL, class: `art${chosen ? " lit" : ""}` }),
    number && h("span", { class: "number" }, number),
    h(
      "div",
      { class: "label" },
      roleIcon(role),
      h("div", {}, h("strong", {}, champion ?? (active ? "Picking…" : "Open")), h("span", {}, player ?? "")),
      change !== undefined && h("b", { class: change >= 0 ? "up" : "down", title: "Win chance this pick added, in points" }, points(change)),
      note && h("b", {}, note),
    ),
  );
}

export const row = (side, cards) => h("section", { class: `row dim ${side}`, "aria-label": `${side} team` }, cards);

/** One pick often moves the chance by less than a point, so the decimal is shown, but small. */
function bigNumber(chance, side) {
  const [whole, decimal] = percent(chance, 1).slice(0, -1).split(".");
  return h("b", { class: `grain melt ${side}` }, whole, h("small", {}, `.${decimal}`));
}

export function banner({ blue, red, chance, left, right, middle }) {
  return h(
    "section",
    { class: "banner" },
    h("div", { class: "half blue" }, left),
    h("div", { class: "score" }, bigNumber(chance, "blue"), h("span", {}, blue)),
    h("div", { class: "score" }, bigNumber(1 - chance, "red"), h("span", {}, red)),
    h("div", { class: "half red" }, right),
    middle && h("div", { class: "notch" }, middle),
  );
}

/** The win chance after every ban and pick, as steps. Each step has the colour of who gained. */
export function stepChart(steps, total, onHover) {
  const width = 460, height = 64;
  const chances = steps.map((step) => step.blue_chance);
  const reach = Math.max(0.02, ...chances.map((c) => Math.abs(c - chances[0]))) * 1.15;
  const x = (index) => (index / total) * width;
  const y = (chance) => height / 2 - ((chance - chances[0]) / reach) * (height / 2 - 4);
  const lines = steps.slice(1).map((step, index) => {
    const from = chances[index], to = step.blue_chance;
    const gained = Math.abs(to - from) < 0.0005 ? "flat" : to > from ? "blue" : "red";
    return s("path", { class: gained, d: `M${x(index)} ${y(from)}V${y(to)}H${x(index + 1)}` });
  });
  const areas = steps.map((step, index) =>
    s("rect", {
      x: x(Math.max(0, index - 1)), y: 0, width: x(1), height, fill: "transparent",
      onmouseenter: () => onHover(step), onmouseleave: () => onHover(null),
    }),
  );
  return s(
    "svg",
    { viewBox: `0 0 ${width} ${height}`, class: "steps", role: "img", "aria-label": "Blue's win chance after every ban and pick" },
    s("line", { class: "zero", x1: 0, x2: width, y1: height / 2, y2: height / 2 }),
    lines,
    areas,
  );
}

export function finishedBoard(report, mine) {
  const cards = (side) =>
    ROLES.map((role) => {
      const pick = report.draft[side].champions.find((c) => c.role === role);
      const player = report.players.find((p) => p.result.side === side && p.result.role === role);
      return card({ side, role, champion: pick.champion, player: player?.result.name, change: pick.edge.value, mine: pick.champion === mine });
    });
  return [cards("blue"), cards("red")];
}
