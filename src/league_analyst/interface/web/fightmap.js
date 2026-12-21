// The map of one fight, and what would change its odds. Shared by real fights and the fight lab.

import { championIcon, h, percent, points, s } from "./core.js";
import { createMap } from "./map.js";

const CLOSE = 0.15;

/** The map with everyone on it, the circle of the fight, and how long the others need to get there. */
export function fightMap(fighters, onDrag, onChoose) {
  const backdrop = createMap({ log: [] }, null);
  const lines = s("svg", { viewBox: "0 0 100 100", "aria-hidden": "true" });
  const node = h("div", { class: "fight-map" }, backdrop.node, lines);
  const icons = new Map();
  const put = (icon, fighter) => {
    icon.style.left = `${fighter.x * 100}%`;
    icon.style.top = `${fighter.y * 100}%`;
    icon.style.opacity = 0.4 + fighter.health * 0.6;
    icon.classList.toggle("dead", fighter.health === 0);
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
          s("text", { x: (fx * 2 + x) / 3, y: (fy * 2 + y) / 3 }, `${seconds} s${fighter.teleports ? " TP" : ""}`),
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

export function optionList(engagement, onTry) {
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
