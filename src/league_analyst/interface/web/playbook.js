// The playbook: champions, wards, arrows and notes on the map, told in steps that play one after the other.

import { api, ask, championIcon, choices, h, s, store, toast } from "./core.js";
import { calm } from "./fx.js";
import { createMap } from "./map.js";
import { championEntry, pickBox } from "./pick.js";
import { activeId, loadPreps } from "./preps.js";

const TOOLS = [["move", "Move"], ["arrow", "Arrow"], ["area", "Area"], ["ward", "Ward"], ["text", "Text"], ["erase", "Erase"]];
const COLOURS = { blue: "#5aa2f7", red: "#f2536a", white: "#f4f5f7" };
/** Map widths per second: about 370 units a second, and a fifth longer than a straight line. */
const SPEED = 0.02;
const STEP_TIME = 1300;
const clamp = (value) => Math.min(0.99, Math.max(0.01, value));
const newPlay = (opponent = "") => ({ name: "New play", opponent, slides: [{ title: "Setup", marks: [] }] });

export function playbookPage(page, state, [address, forTeam]) {
  let id = null, play = newPlay(), saved = {}, now = 0, tool = "move", side = "blue", saving, gone = false, running = false, runs = 0;
  const canvas = h("div", { class: "board-map" });
  const shapes = s("svg", { viewBox: "0 0 100 100", "aria-label": "Your drawing" });
  const pieces = h("div");
  const bar = h("div", { class: "bar-row" });
  const strip = h("div", { class: "slides" });
  const top = h("div", { class: "bar-row" });
  const about = h("p", { class: "soft" });
  canvas.append(createMap({ log: [] }, null).node, shapes, pieces);
  page.replaceChildren(h("div", { class: "page" }, h("header", {}, h("h1", { class: "big" }, "Playbook"), top), h("div", { class: "playbook" }, canvas, h("div", { class: "stack" }, h("div", { class: "tile stack" }, bar, about), strip))));

  const slide = () => play.slides[now];

  function save() {
    clearTimeout(saving);
    saving = setTimeout(async () => {
      id ??= `play-${Date.now().toString(36)}`;
      store.set("play", id);
      try {
        saved[id] = (await api(`plays/${id}`, { method: "PUT", json: play })).saved;
      } catch (error) {
        toast(error.message);
      }
    }, 350);
  }

  function changed() {
    draw();
    save();
  }

  const placeOf = (event) => {
    const box = canvas.getBoundingClientRect();
    return [clamp((event.clientX - box.left) / box.width), clamp((event.clientY - box.top) / box.height)];
  };

  /** Follows the pointer until it is let go. */
  function follow(event, onMove, onEnd) {
    event.preventDefault();
    const move = (e) => onMove(placeOf(e));
    const end = () => {
      removeEventListener("pointermove", move);
      removeEventListener("pointerup", end);
      removeEventListener("pointercancel", end);
      onEnd?.();
    };
    addEventListener("pointermove", move);
    addEventListener("pointerup", end);
    addEventListener("pointercancel", end);
  }

  canvas.onpointerdown = (event) => {
    if (event.button || running || event.target.closest(".piece, .shape")) return;
    const [x, y] = placeOf(event);
    if (tool === "ward") slide().marks.push({ kind: "ward", x, y, side, label: "", to: null });
    else if (tool === "text") {
      ask("What should it say?", { yes: "Place it", field: "A short note" }).then((label) => {
        if (!label) return;
        slide().marks.push({ kind: "text", x, y, side, label, to: null });
        changed();
      });
      return;
    } else if (tool === "arrow" || tool === "area") {
      const mark = { kind: tool, x, y, side, label: "", to: [x, y] };
      slide().marks.push(mark);
      return follow(event, (to) => { mark.to = to; drawShapes(); }, () => {
        // A press without a drag would leave something nobody can see.
        if (Math.hypot(mark.to[0] - x, mark.to[1] - y) < 0.02) slide().marks.pop();
        changed();
      });
    } else return;
    changed();
  };

  function touch(mark, event) {
    if (running) return;
    if (tool === "erase") {
      slide().marks.splice(slide().marks.indexOf(mark), 1);
      return changed();
    }
    const [fromX, fromY] = placeOf(event);
    const start = { x: mark.x, y: mark.y, to: mark.to };
    follow(event, ([x, y]) => {
      [mark.x, mark.y] = [clamp(start.x + x - fromX), clamp(start.y + y - fromY)];
      if (start.to) mark.to = [clamp(start.to[0] + x - fromX), clamp(start.to[1] + y - fromY)];
      drawMarks();
    }, changed);
  }

  /** Seconds a champion needs from where it was in the step before. */
  function walk(mark) {
    const before = play.slides[now - 1]?.marks.find((other) => other.kind === "champion" && other.label === mark.label && other.side === mark.side);
    const seconds = before ? Math.round(Math.hypot(before.x - mark.x, before.y - mark.y) / SPEED) : 0;
    return { before, seconds };
  }

  function drawShapes(ghosts = true) {
    const press = (mark) => ({ class: "shape", onpointerdown: (event) => touch(mark, event) });
    shapes.replaceChildren(
      s("defs", {}, Object.entries(COLOURS).map(([name, colour]) => s("marker", { id: `tip-${name}`, viewBox: "0 0 10 10", refX: 7, refY: 5, markerWidth: 4.4, markerHeight: 4.4, orient: "auto" }, s("path", { d: "M0 0L10 5L0 10z", fill: colour })))),
      ...slide().marks.flatMap((mark) => {
        const [x, y] = [mark.x * 100, mark.y * 100];
        const colour = COLOURS[mark.side] ?? COLOURS.white;
        if (mark.kind === "arrow") {
          const line = { x1: x, y1: y, x2: mark.to[0] * 100, y2: mark.to[1] * 100 };
          return [s("line", { ...line, stroke: colour, "stroke-width": 0.75, "marker-end": `url(#tip-${mark.side})` }), s("line", { ...line, ...press(mark), stroke: "transparent", "stroke-width": 4 })];
        }
        if (mark.kind === "area") return [s("circle", { ...press(mark), cx: x, cy: y, r: Math.hypot(mark.to[0] - mark.x, mark.to[1] - mark.y) * 100, fill: `${colour}2b`, stroke: colour, "stroke-width": 0.4, "stroke-dasharray": "1.4 1" })];
        if (mark.kind === "champion" && ghosts) {
          const { before, seconds } = walk(mark);
          if (seconds > 1) return [s("line", { x1: before.x * 100, y1: before.y * 100, x2: x, y2: y, stroke: colour, "stroke-width": 0.35, "stroke-dasharray": "0.9 0.9" }), s("text", { x: (before.x * 50 + mark.x * 50), y: (before.y * 50 + mark.y * 50) }, `${seconds} s`)];
        }
        return [];
      }),
    );
  }

  function drawPieces() {
    pieces.replaceChildren(
      ...slide().marks.filter((mark) => ["champion", "ward", "text"].includes(mark.kind)).map((mark) => {
        const at = `left:${mark.x * 100}%;top:${mark.y * 100}%`;
        const press = { onpointerdown: (event) => touch(mark, event), "data-key": mark.kind === "champion" ? `${mark.side}-${mark.label}` : `${mark.kind}-${mark.x}-${mark.y}` };
        if (mark.kind === "champion") return championIcon(mark.label, { ...press, class: `piece champion ${mark.side}`, style: at, draggable: "false", loading: "eager" });
        if (mark.kind === "ward") return h("i", { ...press, class: `piece ward ${mark.side}`, style: at, title: "Ward" });
        return h("span", { ...press, class: `piece note ${mark.side}`, style: at }, mark.label);
      }),
    );
  }

  function drawMarks() {
    drawShapes();
    drawPieces();
  }

  function addChampion() {
    const taken = new Set(slide().marks.filter((mark) => mark.kind === "champion").map((mark) => mark.label));
    pickBox(`Champion for ${side}`, [{ heading: "Champions", entries: state.champions.filter((c) => !taken.has(c.name)).map(championEntry) }], (name) => {
      const count = slide().marks.filter((mark) => mark.kind === "champion" && mark.side === side).length;
      const [x, y] = side === "blue" ? [0.2 + count * 0.075, 0.86] : [0.5 + count * 0.075, 0.14];
      slide().marks.push({ kind: "champion", x, y, side, label: name, to: null });
      changed();
      return slide().marks.filter((mark) => mark.kind === "champion" && mark.side === side).length < 5;
    });
  }

  function goTo(index) {
    now = index;
    draw();
  }

  async function run() {
    if (running) {
      running = false;
      return draw();
    }
    const mine = ++runs;
    const stopped = () => !running || gone || mine !== runs;
    running = true;
    now = 0;
    draw();
    for (let next = 1; next < play.slides.length && !stopped(); next++) {
      await new Promise((resolve) => setTimeout(resolve, 700));
      if (stopped()) break;
      const from = new Map([...pieces.children].map((piece) => [piece.dataset.key, [piece.offsetLeft, piece.offsetTop]]));
      now = next;
      draw(false);
      if (!calm.matches)
        for (const piece of pieces.children) {
          const old = from.get(piece.dataset.key);
          piece.animate(old ? { left: [`${old[0]}px`, `${piece.offsetLeft}px`], top: [`${old[1]}px`, `${piece.offsetTop}px`] } : { opacity: [0, 1] }, { duration: STEP_TIME, easing: "ease-in-out" });
        }
      await new Promise((resolve) => setTimeout(resolve, STEP_TIME));
    }
    if (stopped()) return;
    running = false;
    draw();
  }

  function draw(ghosts = true) {
    drawShapes(ghosts);
    drawPieces();
    canvas.dataset.tool = tool;
    about.textContent = { move: "Drag anything to move it.", arrow: "Drag from where it starts to where it ends.", area: "Drag outwards from the middle.", ward: "Press the map to place a ward.", text: "Press the map, then write a short note.", erase: "Press something to remove it." }[tool];
    bar.replaceChildren(
      choices("Side", [["blue", "Blue"], ["red", "Red"], ["white", "Neutral"]], side, (next) => (side = next)),
      h("button", { disabled: side === "white", onclick: () => (side === "white" ? toast("Choose blue or red first") : addChampion()) }, "Add champions"),
      choices("Tool", TOOLS, tool, (next) => { tool = next; draw(); }),
    );
    bar.querySelector(".choices").addEventListener("click", () => (bar.children[1].disabled = side === "white"));
    strip.replaceChildren(
      ...play.slides.map((each, i) =>
        h(
          "div",
          { class: `slide${i === now ? " on" : ""}` },
          h("button", { "aria-pressed": String(i === now), "aria-label": `Step ${i + 1}`, onclick: () => goTo(i) }, String(i + 1)),
          h("input", { value: each.title, placeholder: "What happens here", "aria-label": `What happens in step ${i + 1}`, maxlength: 80, onfocus: () => i !== now && goTo(i), onchange: (event) => { each.title = event.target.value; save(); } }),
          h("button", { title: "Remove this step", "aria-label": `Remove step ${i + 1}`, disabled: play.slides.length === 1, onclick: () => { play.slides.splice(i, 1); now = Math.min(now, play.slides.length - 1); changed(); } }, "×"),
        ),
      ),
      h("div", { class: "bar-row" }, h("button", { onclick: () => { play.slides.splice(now + 1, 0, { title: "", marks: structuredClone(slide().marks.filter((mark) => mark.kind !== "arrow")) }); now += 1; changed(); } }, "Add a step"), h("button", { class: "primary", disabled: play.slides.length < 2, onclick: run }, running ? "Stop" : "Play it")),
      h("p", { class: "small" }, "A new step starts where the last one ended. Move the champions, and the map shows how long they need to walk there."),
    );
  }

  function drawTop() {
    top.replaceChildren(
      h("input", { class: "plan-name", value: play.name, "aria-label": "Name of this play", maxlength: 60, onchange: (event) => { play.name = event.target.value.trim() || "Play"; save(); } }),
      h("input", { value: play.opponent, placeholder: "Against", "aria-label": "Opponent", maxlength: 80, list: "play-teams", onchange: (event) => { play.opponent = event.target.value.trim(); save(); } }),
      h("datalist", { id: "play-teams" }, [...new Set(Object.values(saved).map((p) => p.opponent).filter(Boolean))].map((name) => h("option", { value: name }))),
      h(
        "select",
        { "aria-label": "Saved plays", onchange: (event) => open(event.target.value) },
        h("option", { value: "" }, "Your plays"),
        h("option", { value: "new" }, "Start a new play"),
        id && saved[id] && h("option", { value: "delete" }, "Delete this play"),
        Object.entries(saved).filter(([key]) => key !== id).map(([key, other]) => h("option", { value: key }, other.opponent ? `${other.name}, ${other.opponent}` : other.name)),
      ),
    );
  }

  async function open(key) {
    clearTimeout(saving);
    if (key === "delete") {
      if (!(await ask(`Delete “${play.name}”?`, { detail: "This can't be undone.", yes: "Delete it" }))) return drawTop();
      await api(`plays/${id}`, { method: "DELETE" });
      delete saved[id];
      key = "new";
    }
    if (!key) return;
    [id, now] = [key === "new" ? null : key, 0];
    play = id ? structuredClone(saved[id]) : newPlay(play.opponent);
    if (id) store.set("play", id);
    drawTop();
    draw();
  }

  Promise.all([api("plays"), loadPreps()]).then(([answer, { preps }]) => {
    if (gone) return;
    saved = answer.plays;
    const wanted = address && address !== "new" ? address : address === "new" ? null : store.get("play", null);
    if (saved[wanted]) [id, play] = [wanted, structuredClone(saved[wanted])];
    else play = newPlay(forTeam ?? preps[activeId()]?.opponent ?? "");
    drawTop();
    draw();
  });
  return () => {
    gone = true;
    running = false;
  };
}
