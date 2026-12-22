// An online draft, as both teams and spectators see it. It only talks to the room, never to the app.

import { card, row } from "./board.js";
import { api, ask as question, championIcon, choices, h, keeper, learnChampions, loading, named, title, toast } from "./core.js";
import { takeOff } from "./draftfx.js";
import { move, reveal } from "./fx.js";

const [name, key] = location.hash.slice(1).split("/");
const ask = (path, options = {}) => api(path, { root: "/", seat: key, ...options });
const act = (action, json = {}) => ask(`rooms/${name}/${action}`, { method: "POST", json }).then(draw).catch((error) => toast(error.message));
const BANS = [0, 1, 2, 3, 4, 5, 12, 13, 14, 15];
const PICKS = [6, 7, 8, 9, 10, 11, 16, 17, 18, 19];
const PICK_TURNS = "FSSFFSSFFS";
const BAN_TURNS = "FSFSFSSFSF";
const PLACES = ["Pick 1", "Pick 2", "Pick 3", "Pick 4", "Pick 5"];

let champions = [], state = null, chosen = null, search = "", received = 0;
const keep = keeper();
const board = h("div", { class: "board" });
const top = h("header", { class: "room-top" });
const clock = h("b", { class: "time", role: "timer" });
const panel = h("aside", { class: "panel" });
const grid = h("div", { class: "grid" });
const field = h("input", { type: "search", placeholder: "Search champions", "aria-label": "Search champions", oninput: () => { search = field.value; drawGrid(); } });
const lock = h("button", { class: "primary", style: "min-height:64px;font-size:20px", onclick: () => chosen && act("lock", { champion: chosen }) }, "Lock in");
document.body.append(h("div", { class: "room-page" }, top, h("div", { class: "draft" }, board, panel)));

/** The turns of one side. F is the team that picks first. */
const turnsOf = (letters, first) => [...letters].map((letter, i) => ((letter === "F") === first ? i : -1)).filter((i) => i >= 0);

function draw(next) {
  if (state && next.version < state.version) return;
  const before = state?.series.games.at(-1).champions.length, shown = state?.hovered;
  state = next;
  received = performance.now();
  const { series, turn, seat, hovered, joined } = state;
  const game = series.games.at(-1);
  if (game.champions.length !== before) chosen = null;
  // A champion that was just locked in flies from the list to its place, for both teams.
  const locked = before !== undefined && game.champions.length === before + 1 ? game.champions.at(-1) : null;
  const flight = locked && takeOff(board, panel, grid.querySelector(`img[alt="${CSS.escape(locked)}"]`));
  const teamOn = (side) => series.teams[(game.first_team_side === "blue") === (side === "blue") ? 0 : 1];
  const mine = turn && turn.seat === seat;
  const first = game.first_pick;

  top.replaceChildren(
    h("h1", {}, series.name),
    h("p", { class: "soft" }, `Game ${series.games.length} of ${series.best_of}. ${series.teams[0].name} ${series.score[0]}, ${series.teams[1].name} ${series.score[1]}.`),
    h("p", {}, seat === null ? "You are watching" : `You draft for ${series.teams[seat].name}`),
    clock,
  );

  const cards = (side) =>
    turnsOf(PICK_TURNS, side === first).map((slot, i) => {
      const at = PICKS[slot];
      const active = turn?.action === "pick" && game.champions.length === at;
      const champion = game.champions[at] ?? (active ? hovered : null);
      const look = { side, role: ["top", "jungle", "mid", "bot", "support"][i], champion, active: active && !hovered, number: champion && PLACES[i], player: active ? (hovered ? "Showing" : "") : champion ? "Locked in" : "" };
      const node = keep([look, state.series.games.length], () => {
        const made = card(look);
        made.querySelector(".role")?.remove();
        return made;
      });
      if (active && hovered) node.style.opacity = 0.65;
      if (active && hovered && hovered !== shown) queueMicrotask(() => move(node.querySelector(".art"), { opacity: [0, 1], scale: [1.12, 1] }, { duration: 260 }));
      return node;
    });
  const bans = (side) =>
    h("div", { class: "bans" }, turnsOf(BAN_TURNS, side === first).map((slot) => {
      const at = BANS[slot];
      const active = turn?.action === "ban" && game.champions.length === at;
      const champion = game.champions[at] ?? (active ? hovered : null);
      return h("span", { class: active ? "next" : "", title: champion }, champion && keep(["ban", side, champion], () => championIcon(champion, { loading: "eager" })));
    }));
  const half = (side) => h("div", { class: `half ${side}` }, h("strong", {}, teamOn(side).name), bans(side));
  board.style.gridTemplateRows = "minmax(0,1fr) auto minmax(0,1fr)";
  board.replaceChildren(row("blue", cards("blue")), h("section", { class: "banner", style: "grid-template-columns:1fr 1fr;min-height:130px" }, half("blue"), half("red")), row("red", cards("red")));

  let head, about;
  if (joined.length < 2) [head, about] = ["Waiting for the other team", "The clock starts when both teams have opened their link."];
  else if (series.over) [head, about] = ["Series over", `${series.teams[series.score[0] > series.score[1] ? 0 : 1].name} won ${Math.max(...series.score)}–${Math.min(...series.score)}.`];
  else if (!turn) [head, about] = ["Draft complete", seat === null ? "Waiting for the result." : "Play the game, then say who won. The next draft opens with the sides swapped."];
  else [head, about] = [mine ? `Your ${turn.action}` : `${title(turn.side)} ${turn.action}s`, mine ? "Press a champion to show it, then lock it in. If the time runs out, the one you are showing is locked in." : `${teamOn(turn.side).name} are choosing.`];
  const over = !turn && !series.over && joined.length === 2;
  panel.replaceChildren(
    ...[
      h("header", { class: "turn" }, h("h1", { class: turn && joined.length === 2 ? turn.side : null }, head), h("p", {}, about)),
      over && seat !== null && choices("Winner", [[true, series.teams[0].name], [false, series.teams[1].name]], null, async (won) => ((await question(`${series.teams[won ? 0 : 1].name} won this game?`, { yes: "Yes, they won" })) ? act("result", { firstTeamWon: won }) : draw(state))),
      turn && seat !== null && !game.champions.length && choices("Who picks first", ["blue", "red"].map((side) => [side, `${title(side)} picks first`]), first, (side) => act("first", { side })),
      mine && lock,
      turn && seat !== null && field,
      turn && seat !== null && grid,
      series.used.at(-2)?.length > 0 && h("div", {}, h("h3", { style: "margin-bottom:6px" }, "Already played"), h("div", { class: "lineup", style: "flex-wrap:wrap" }, series.used.at(-2).map((champion) => championIcon(champion)))),
      seat !== null && !turn && h("button", { onclick: savePlan }, "Save to my plans"),
    ].filter(Boolean),
  );
  drawGrid();
  tick();
  if (flight) flight.land(locked);
  else if (locked) {
    const node = board.querySelector(`.card[data-champion="${CSS.escape(locked)}"]`);
    if (node) reveal(node);
  }
}

function drawGrid() {
  if (!state?.turn) return;
  const { series, turn, seat } = state;
  const gone = new Set([...series.games.at(-1).champions, ...(series.used.at(-2) ?? [])]);
  const mine = turn.seat === seat && state.joined.length === 2;
  lock.disabled = !mine || !chosen;
  lock.textContent = chosen ? `Lock in ${chosen}` : "Choose a champion";
  grid.replaceChildren(
    ...named(search, champions).map((c) => {
      const button = keep(["grid", c.name], () => h("button", { title: c.name, onclick: () => { chosen = c.name; act("hover", { champion: c.name }); } }, championIcon(c.name)));
      button.disabled = !mine || gone.has(c.name);
      if (c.name === chosen) button.setAttribute("aria-pressed", "true");
      else button.removeAttribute("aria-pressed");
      return button;
    }),
  );
}

function tick() {
  if (state?.secondsLeft === null || state?.secondsLeft === undefined) return void (clock.textContent = "");
  const left = Math.max(0, state.secondsLeft - (performance.now() - received) / 1000);
  clock.textContent = Math.ceil(left);
  clock.classList.toggle("late", left < 6);
}

/** Only works for the person whose computer runs the app. */
async function savePlan() {
  const { name: planName, teams, best_of, fearless, games } = state.series;
  try {
    await api(`plans/room-${name.replace(/[^\w-]/g, "")}`, { method: "PUT", json: { name: `${planName}, online`, teams, best_of, fearless, games } });
    toast("Saved. You'll find it under Plans in the draft room");
  } catch {
    toast("Only the person who opened the room can save it");
  }
}

async function follow() {
  let after = -1;
  for (;;) {
    try {
      const next = await ask(`rooms/${name}?after=${after}`);
      after = next.version;
      if (!state || next.version !== state.version) draw(next);
      else [state, received] = [next, performance.now()];
    } catch (error) {
      if (!state) return void document.body.replaceChildren(h("div", { class: "empty" }, h("h1", {}, "This room can't be opened"), h("p", {}, error.message)));
      await new Promise((resolve) => setTimeout(resolve, 2000));
    }
  }
}

board.append(loading("Opening the room"));
setInterval(tick, 200);
({ champions } = await ask("champions"));
champions.sort((a, b) => a.name.localeCompare(b.name));
learnChampions(champions);
if (key) await act("join");
follow();
document.title = `${state?.series.name ?? "Draft"}, LeagueAnalyst`;
