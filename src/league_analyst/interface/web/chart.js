// Win chance over time, with a bar for every moment: up for blue, down for red.

import { h, mmss, percent, points, s, thousands } from "./core.js";

const LABEL_SPACE = 18;
const SLANT = 5;

export function createChart(game, turning, onSeek, onMoment) {
  const { timeline, blue_win_probability: chances, moments } = game;
  const start = timeline[0].clock;
  const end = timeline.at(-1).clock;
  const node = h("div", { class: "chart" });
  const tip = h("div", { class: "tip", hidden: true });
  const bars = new Map();
  let x = () => 0;
  let y = () => 0;
  let cursor, dot, chosen, dragging = false;

  function half(side, line, middle, from, to, width) {
    const clip = `url(#half-${side})`;
    return [
      s("clipPath", { id: `half-${side}` }, s("rect", { x: 0, y: from, width, height: to - from })),
      s("path", { class: `area ${side}`, "clip-path": clip, d: `M0,${middle}L${line}L${width},${middle}Z` }),
      s("path", { class: `line ${side}`, "clip-path": clip, d: `M${line}` }),
    ];
  }

  function bar(moment, middle, tallest) {
    const swing = moment.after - moment.before;
    const side = swing >= 0 ? "blue" : "red";
    const up = side === "blue" ? -1 : 1;
    const isTurning = turning.includes(moment);
    const width = isTurning ? 7 : 4;
    const peak = middle + up * Math.max(4, Math.min(tallest, Math.abs(swing) * tallest * 3.2));
    const left = x((moment.start + moment.end) / 2) - width / 2;
    const lean = -up * SLANT;
    return s(
      "path",
      {
        class: `moment-bar ${side}${isTurning ? " turning" : ""}`,
        d: `M${left} ${middle}L${left + lean} ${peak}H${left + lean + width}L${left + width} ${middle}Z`,
        onclick: () => onMoment(moment),
      },
      s("title", {}, `${mmss(moment.start)}: ${points(Math.abs(swing), 0)} points for ${side}`),
    );
  }

  function draw() {
    const { clientWidth: width, clientHeight: height } = node;
    if (!width || !height) return;
    const top = 6;
    const bottom = height - LABEL_SPACE;
    x = (clock) => ((clock - start) / (end - start)) * width;
    y = (chance) => top + (1 - chance) * (bottom - top);
    const line = timeline.map((t, i) => `${x(t.clock).toFixed(1)},${y(chances[i]).toFixed(1)}`).join("L");
    const middle = y(0.5);
    bars.clear();
    for (const moment of moments) bars.set(moment, bar(moment, middle, (bottom - top) / 2));
    const labels = [];
    for (let minute = Math.ceil(start / 300) * 5 || 5; minute * 60 < end - 30; minute += 5)
      labels.push(s("text", { x: x(minute * 60), y: height - 3 }, `${minute}:00`));
    cursor = s("line", { class: "cursor", y1: 0, y2: bottom });
    dot = s("circle", { class: "dot", r: 4 });
    const svg = s(
      "svg",
      { width, height, role: "img", "aria-label": "Blue's win chance over the game" },
      s("line", { class: "zero", x1: 0, x2: width, y1: middle, y2: middle }),
      half("blue", line, middle, 0, middle, width),
      half("red", line, middle, middle, bottom + 6, width),
      [...bars.values()],
      labels,
      cursor,
      dot,
    );
    const clockAt = (event) => {
      const share = (event.clientX - node.getBoundingClientRect().left) / width;
      return Math.min(end, Math.max(start, start + share * (end - start)));
    };
    svg.onpointerdown = (event) => {
      if (event.target.closest(".moment-bar")) return;
      dragging = true;
      svg.setPointerCapture(event.pointerId);
      onSeek(clockAt(event));
    };
    svg.onpointerup = svg.onpointercancel = () => (dragging = false);
    svg.onpointermove = (event) => {
      const clock = clockAt(event);
      if (dragging) onSeek(clock);
      showTip(clock, width);
    };
    svg.onpointerleave = () => (tip.hidden = true);
    node.replaceChildren(svg, tip);
    select(chosen);
  }

  function showTip(clock, width) {
    const index = Math.max(0, timeline.findLastIndex((t) => t.clock <= clock));
    const lead = timeline[index].blue.gold - timeline[index].red.gold;
    tip.hidden = false;
    tip.textContent =
      `${mmss(clock)} · blue ${percent(chances[index])} · ` +
      `${lead >= 0 ? "blue" : "red"} +${thousands(Math.abs(lead))} gold`;
    tip.style.left = `${Math.min(width - tip.offsetWidth, Math.max(0, x(clock) + 10))}px`;
  }

  function move(clock, chance) {
    if (!cursor) return;
    cursor.setAttribute("x1", x(clock));
    cursor.setAttribute("x2", x(clock));
    dot.setAttribute("cx", x(clock));
    dot.setAttribute("cy", y(chance));
  }

  function select(moment) {
    chosen = moment;
    for (const [each, shape] of bars) shape.classList.toggle("chosen", each === moment);
  }

  return { node, draw, move, select };
}
