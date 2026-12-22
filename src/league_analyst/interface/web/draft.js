// The draft room: a whole series, with live win chances, plans for every lane, and similar pro games.

import { banner, card, row, stepChart } from "./board.js";
import { api, art, ask, championIcon, choices, h, keeper, loading, named, percent, points, ROLES, roleIcon, send, SIDES, store, title, toast } from "./core.js";
import { fold, odds, takeOff, twin, unfold } from "./draftfx.js";
import { exchange, move } from "./fx.js";
import { inviteBox } from "./invite.js";
import { planRow } from "./plan.js";
import { loadPreps, scoutOf } from "./preps.js";
import { proGame } from "./pro.js";

const TOTAL = 20;
const FEWEST_PLAYED = 2;
/** The plan where the app drafts for the other team. It has one name, so practising never fills your list. */
const PRACTICE = "practice";
const THINKING = 1300;
const other = (side) => (side === "blue" ? "red" : "blue");
const newId = () => `plan-${Date.now().toString(36)}`;
const newGame = (first = "blue") => ({ champions: [], first_team_side: first, first_pick: "blue", won_by_first_team: null, note: "" });
const newSeries = () => ({
  name: "New plan",
  teams: [{ name: "Gen.G", players: {} }, { name: "Bilibili Gaming", players: {} }],
  best_of: 5,
  fearless: true,
  games: [newGame()],
});
/** Where the picks are among the twenty bans and picks. */
export const picksOf = (game) => [...game.champions.slice(6, 12), ...game.champions.slice(16, 20)];

export function draftPage(page, state) {
  const rosters = Object.fromEntries(state.teams.map((team) => [team.name, team.players]));
  let { id, series, number } = { id: newId(), series: newSeries(), number: 0, ...store.get("series", {}) };
  number = Math.min(number, series.games.length - 1);
  let shows = store.get("draft-shows", "best"), said = null;
  let plans = {}, role = null, search = "", request = 0, open = null, view = null, similar = null, saving, squad = null, preps = {};
  const pools = {};
  const keep = keeper();

  const board = h("div", { class: "board" });
  const panel = h("aside", { class: "panel" });
  const grid = h("div", { class: "grid" });
  page.replaceChildren(h("div", { class: "draft" }, board, panel));

  const game = () => series.games[number];
  const teamOn = (side) => series.teams[(game().first_team_side === "blue") === (side === "blue") ? 0 : 1];
  const usedBefore = (count) => (series.fearless ? series.games.slice(0, count).flatMap(picksOf) : []);

  /** The side the app drafts for, while practising. */
  const rival = () => {
    if (id !== PRACTICE) return null;
    const theirs = series.teams[1].name === squad?.name ? 0 : 1;
    return SIDES.find((side) => teamOn(side) === series.teams[theirs]);
  };
  const sideAt = (count) => view.steps[count + 1]?.move.side;

  const playersOf = (name) => (name === squad?.name ? squad.players : rosters[name] ?? {});

  /** Who on this team plays each champion. Yours comes from your team page, the others from their latest games. */
  function poolOf(side) {
    const { name } = teamOn(side);
    if (name === squad?.name) return Object.fromEntries(ROLES.flatMap((place) => (squad.pools[place] ?? []).map((champion) => [champion, squad.players[place] || place])));
    if (!pools[name]) {
      pools[name] = {};
      const prep = Object.values(preps).find((each) => each.opponent === name) ?? { opponent: name };
      if (rosters[name] || prep.players)
        scoutOf(prep)
          .then(({ players }) => {
            for (const player of players) for (const pick of player.pool) if (pick.games >= FEWEST_PLAYED) pools[name][pick.champion] ??= `${player.name}, ${pick.games} games`;
            if (view && !similar) drawPanel();
          })
          .catch(() => {});
    }
    return pools[name];
  }

  function save() {
    store.set("series", { id, series, number });
    clearTimeout(saving);
    saving = setTimeout(async () => {
      plans[id] = (await api(`plans/${id}`, { method: "PUT", json: series })).saved;
    }, 500);
  }

  /** True when the board shows the new state. */
  async function update() {
    const mine = ++request, before = view?.steps.at(-1).blue_chance;
    const teams = Object.fromEntries(SIDES.map((side) => [side, { name: teamOn(side).name, players: playersOf(teamOn(side).name) }]));
    try {
      const answer = await send("draft", { champions: game().champions, unavailable: usedBefore(number), teams, firstPick: game().first_pick ?? "blue" });
      if (mine !== request) return false;
      view = answer;
    } catch (error) {
      game().champions.pop();
      toast(error.message);
      return false;
    }
    save();
    drawBoard();
    drawPanel();
    if (before !== undefined && !flying) odds(board, [before * 100, 100 - before * 100]);
    if (view.next_side && view.next_side === rival() && view.likely.length) setTimeout(() => mine === request && page.isConnected && answer(), THINKING);
    return true;
  }

  /** The other team moves: often what is likeliest, and sometimes something else, as real teams do. */
  function answer() {
    let left = Math.random() * view.likely.reduce((sum, guess) => sum + guess.chance, 0);
    const guess = view.likely.find(({ chance }) => (left -= chance) <= 0) ?? view.likely[0];
    said = { ...guess, action: view.next_action, team: teamOn(view.next_side).name };
    choose(guess.champion, panel.querySelector(`.suggestions img[alt="${CSS.escape(guess.champion)}"]`));
  }

  function practise() {
    const { name, teams, best_of, fearless } = series, { first_team_side, first_pick } = game();
    if (id === PRACTICE) {
      id = newId();
      series = { ...series, name: `${name}, both sides` };
      toast("You draft both sides now. This is a plan of its own");
      return update();
    }
    id = PRACTICE;
    number = 0;
    const theirs = teams[teams[1].name === squad?.name ? 0 : 1].name;
    series = { name: `Practice against ${theirs}`, teams: structuredClone(teams), best_of, fearless, games: [{ ...newGame(first_team_side), first_pick }] };
    said = similar = null;
    goTo(0);
  }

  let flying = false;
  /** `image` is the picture that was pressed. It flies to its place on the board. */
  async function choose(champion, image) {
    const flight = open ? null : takeOff(board, panel, image);
    // A change to an earlier game could take away champions that later games use.
    game().champions.push(champion);
    similar = null;
    flying = Boolean(flight);
    const drawn = await update();
    flying = false;
    if (drawn) flight?.land(champion);
    else flight?.drop();
  }

  async function goTo(next) {
    const side = next < number ? -1 : 1;
    number = next;
    open = similar = null;
    if (await update()) [...board.querySelectorAll(".card")].forEach((each, i) => move(each, { translate: [`${side * 44}px 0`, "0 0"], opacity: [0, 1] }, { duration: 320, delay: (i % ROLES.length) * 18 }));
  }

  function drawBoard() {
    const moves = view.steps.slice(1).map((step) => ({ ...step.move, change: step.change }));
    const chance = view.steps.at(-1).blue_chance;
    const cards = (side) => {
      const picks = moves.filter((m) => m.side === side && m.action === "pick");
      let waiting = view.next_action === "pick" && view.next_side === side;
      return ROLES.map((place) => {
        const champion = view.draft[side].picks[place];
        const pick = picks.findIndex((m) => m.champion === champion);
        const active = !champion && waiting;
        if (active) waiting = false;
        const chosen = open?.side === side && open.role === place;
        const shown = {
          side, role: place, champion, active, chosen,
          player: view.draft[side].players[place],
          number: champion && `Pick ${pick + 1}`,
          change: champion && picks[pick].change,
        };
        return keep(shown, () => card({ ...shown, onOpen: () => showPlan(chosen ? null : { side, role: place }) }));
      });
    };
    const bans = (side) => {
      const banned = moves.filter((m) => m.side === side && m.action === "ban");
      return h(
        "div",
        { class: "bans", "aria-label": `${side} bans` },
        Array.from({ length: 5 }, (_, i) => {
          const ban = banned[i];
          const next = i === banned.length && view.next_action === "ban" && view.next_side === side;
          return h("span", { class: next ? "next" : "", title: ban && `${ban.champion} banned: ${points(ban.change, 2)} points` }, ban && keep(["ban", side, ban.champion], () => championIcon(ban.champion, { loading: "eager" })));
        }),
      );
    };
    const teamSelect = (side) =>
      h(
        "select",
        { "aria-label": `${side} team`, onchange: (event) => { teamOn(side).name = event.target.value; update(); } },
        [...new Set(["Unknown team", ...(squad ? [squad.name] : []), teamOn(side).name, ...Object.keys(rosters)])].map((name) => h("option", { selected: name === teamOn(side).name }, name)),
      );
    const caption = h("p", {}, describe(null));
    function describe(step) {
      if (!step) return game().champions.length ? `${game().champions.length} of ${TOTAL} bans and picks` : "Point at a step to see what it changed";
      if (!step.move) return `Before the draft: ${percent(step.blue_chance, 1)} for blue`;
      return `${title(step.move.side)} ${step.move.action} ${step.move.champion}: ${points(step.change)} points`;
    }
    const chart = stepChart(view.steps, TOTAL, (step) => (caption.textContent = describe(step)));
    const rowOf = (side) => {
      if (open?.side !== other(side)) return row(side, cards(side));
      const [mine, theirs] = [view.draft[open.side], view.draft[side]];
      const champion = mine.picks[open.role];
      if (!champion) return row(side, cards(side));
      return planRow({
        side: open.side, champion, role: open.role, against: theirs.picks[open.role], enemies: Object.values(theirs.picks),
        onClose: () => showPlan(null),
      });
    };
    const rows = [rowOf("blue"), rowOf("red")];
    board.replaceChildren(
      seriesBar(),
      rows[0],
      banner({ blue: "to win", red: "to win", chance, left: [teamSelect("blue"), bans("blue")], right: [teamSelect("red"), bans("red")], middle: [chart, caption] }),
      rows[1],
    );
  }

  /** Opens the plan of a card over the row across, or folds it back. */
  function showPlan(next) {
    const at = (where) => where && board.querySelector(`.row.${where.side} .card:nth-child(${ROLES.indexOf(where.role) + 1})`);
    const was = open, plan = board.querySelector(".plan"), back = plan && fold(plan, at(was), () => board.querySelector(`.row.${other(was.side)}`));
    const covered = next && board.querySelector(`.row.${other(next.side)}`), old = covered && twin(covered);
    open = next;
    drawBoard();
    if (next) unfold(board.querySelector(".plan"), at(next), old);
    else back?.();
  }

  function seriesBar() {
    const games = Array.from({ length: series.best_of }, (_, i) => {
      const result = series.games[i]?.won_by_first_team;
      return h(
        "button",
        {
          class: result === null || result === undefined ? "" : result ? "won" : "lost",
          "aria-pressed": String(i === number), disabled: i >= series.games.length, title: `Game ${i + 1}`, onclick: () => goTo(i),
        },
        String(i + 1),
      );
    });
    const names = h(
      "select",
      { "aria-label": "Saved plans", onchange: (event) => pickPlan(event.target.value) },
      h("option", { value: "" }, "Plans"),
      h("option", { value: "new" }, "Start a new plan"),
      h("option", { value: "copy" }, "Duplicate this plan"),
      Object.keys(plans).length > 1 && h("option", { value: "delete" }, "Delete this plan"),
      Object.entries(plans).filter(([key]) => key !== id).map(([key, plan]) => h("option", { value: `open:${key}` }, plan.name)),
    );
    const used = usedBefore(number).length;
    return h(
      "header",
      { class: "series" },
      h("input", { class: "plan-name", value: series.name, "aria-label": "Name of this plan", maxlength: 60, onchange: (event) => { series.name = event.target.value.trim() || "Plan"; save(); } }),
      names,
      h("div", { class: "choices", role: "group", "aria-label": "Games" }, games),
      h("select", { "aria-label": "Length", onchange: (event) => { const length = Number(event.target.value); if (length < series.games.length) { toast("This plan already has more games than that"); return drawBoard(); } series.best_of = length; update(); } }, [1, 3, 5].map((n) => h("option", { value: n, selected: n === series.best_of }, `Best of ${n}`))),
      h("button", { "aria-pressed": String(series.fearless), title: "Every champion can only be picked once in the series", onclick: () => { series.fearless = !series.fearless; update(); } }, "Fearless"),
      used > 0 && h("span", { class: "soft" }, `${used} champions used`),
      h("div", { class: "actions" },
      h("button", { "aria-pressed": String(id === PRACTICE), title: id === PRACTICE ? "Stop, and draft both sides yourself" : `The app drafts for the other team, the way ${series.teams[1].name} really do`, disabled: !view.likely.length && Boolean(view.next_action), onclick: practise }, "Practice"),
      h("button", { onclick: () => inviteBox(series, number) }, "Draft online")),
    );
  }

  async function pickPlan(choice) {
    if (choice === "new") [id, series, number] = [newId(), newSeries(), 0];
    else if (choice === "copy") {
      id = newId();
      series = { ...structuredClone(series), name: `${series.name}, copy` };
      toast("This is the copy. The original is saved");
    } else if (choice === "delete") {
      if (!(await ask(`Delete “${series.name}”?`, { detail: "This can't be undone.", yes: "Delete it" }))) return drawBoard();
      await api(`plans/${id}`, { method: "DELETE" });
      delete plans[id];
      [id, series] = Object.entries(plans)[0];
      number = 0;
    } else if (choice.startsWith("open:")) {
      id = choice.slice(5);
      [series, number] = [plans[id], 0];
    } else return;
    series = { name: series.name, teams: series.teams, best_of: series.best_of, fearless: series.fearless, games: series.games };
    goTo(number);
  }

  const fill = (nodes, side) => (side ? exchange(panel, nodes, { side }) : panel.replaceChildren(...nodes));

  function drawPanel(way) {
    const { next_action: action, next_side: side } = view;
    if (similar) return drawSimilar();
    const locked = number < series.games.length - 1, thinking = action && side === rival();
    const likely = view.likely.length > 0 && (thinking || shows === "likely"), team = action && teamOn(side).name;
    const about = thinking
      ? `${team} are thinking. This is what they usually do here.`
      : likely
        ? `What ${team} will probably ${action}. The real one is among the first five ${percent(state.habits[action])} of the time.`
        : action === "ban" ? "Best bans are champions the other team would gain most from." : "Best picks add the most to the win chance right now.";
    const head = action
      ? h("header", { class: "turn" }, said && rival() && !thinking && h("p", { class: "said" }, h("strong", {}, `${said.team} ${said.action === "ban" ? "banned" : "picked"} ${said.champion}. `), said.reason), h("h1", { class: side }, `${title(side)} ${action}s`), h("p", {}, about))
      : h("header", { class: "turn" }, h("h1", {}, "Draft complete"), h("p", {}, summary()));
    const which = view.likely.length > 0 && !thinking && choices("Which champions to show", [["best", "Best"], ["likely", "Likely"]], shows, (next, way) => { shows = next; store.set("draft-shows", next); drawPanel(way); });
    const line = (champion, note, about, number) =>
      h(
        "li",
        {},
        h(
          "button",
          {
            disabled: thinking,
            onclick: (event) => choose(champion, event.currentTarget.querySelector(":scope > img")),
            // Pictures are large, so they load when somebody points at them.
            onpointerenter: (event) => event.currentTarget.querySelector(".art") ?? event.currentTarget.prepend(art(champion, side)),
          },
          championIcon(champion),
          h("span", {}, h("strong", {}, champion), h("small", { title: about }, note)),
          number,
        ),
      );
    const suggestions = h(
      "ol",
      { class: "suggestions dim" },
      likely
        ? view.likely.slice(0, thinking ? undefined : view.suggestions.length).map((guess) => line(guess.champion, guess.reason, guess.reason, h("b", { title: `Chance that this is the next ${action}` }, percent(guess.chance))))
        : view.suggestions.map((option) =>
            line(
              option.champion,
              `${title(option.role)}, ${option.games ? `played ${option.games}×` : "never played"}`,
              `Games by ${action === "ban" ? "their" : "your"} player`,
              h("b", { class: option.gain >= 0 ? "up" : "down" }, points(option.gain, action === "ban" ? 2 : 1)),
            ),
          ),
    );
    const field = h("input", { type: "search", placeholder: "Search champions", "aria-label": "Search champions", value: search, oninput: (event) => { search = event.target.value; drawGrid(action); }, onkeydown: (event) => { if (event.key === "Enter") grid.querySelector("button:not(:disabled)")?.click(); } });
    const filters = h(
      "div",
      { class: "filters" },
      ROLES.map((place) => {
        const button = h("button", { title: title(place), "aria-label": title(place), "aria-pressed": String(role === place), onclick: () => { role = role === place ? null : place; for (const b of filters.children) b.setAttribute("aria-pressed", String(b === button && role !== null)); drawGrid(action); } }, roleIcon(place));
        return button;
      }),
    );
    const empty = game().champions.length === 0;
    const gone = new Set([...game().champions, ...usedBefore(number)]);
    const planned = (Object.values(preps).find((prep) => prep.plan === id)?.bans ?? []).filter((champion) => !gone.has(champion));
    const banList = action === "ban" && planned.length > 0 && h("div", { class: "ban-plan" }, h("small", {}, "Your ban list"), planned.map((champion) => h("button", { title: `Ban ${champion}`, "aria-label": `Ban ${champion}`, onclick: (event) => choose(champion, event.currentTarget.firstChild) }, championIcon(champion))));
    const picked = SIDES.flatMap((s) => Object.keys(view.draft[s].picks)).length;
    fill(
      [
        head,
        empty && !locked && choices("Who picks first", SIDES.map((s) => [s, `${title(s)} picks first`]), game().first_pick ?? "blue", (first) => { game().first_pick = first; update(); }),
        thinking ? suggestions : action ? [banList, which, suggestions, h("div", { class: "find" }, field, filters), h("p", { class: "pool-key" }, SIDES.map((s) => h("span", { class: s }, `${teamOn(s).name} plays it`))), grid] : afterDraft(),
        picked >= 3 && h("button", { onclick: findSimilar }, "Find pro games like this"),
        h(
          "footer",
          {},
          h("button", { disabled: empty || locked, title: locked ? "Later games build on this one" : null, onclick: undo }, "Undo"),
          h("button", { disabled: empty || locked, onclick: () => { game().champions = []; open = said = null; update(); } }, "Restart"),
          h("button", { disabled: !empty || locked, title: empty ? null : "Restart the draft first", onclick: () => { game().first_team_side = other(game().first_team_side); update(); } }, "Swap sides"),
          number > 0 && !locked && h("button", { onclick: () => { series.games.pop(); series.games.at(-1).won_by_first_team = null; goTo(number - 1); } }, "Remove this game"),
        ),
      ].flat().filter(Boolean),
      way,
    );
    if (action && !thinking) drawGrid(action);
  }

  function undo() {
    const { champions } = game();
    champions.pop();
    // While practising, it goes back to your own last move.
    while (rival() && champions.length && sideAt(champions.length) === rival()) champions.pop();
    open = said = null;
    update();
  }

  function timing({ side, champions, checks }) {
    const length = (until, i) => (until ? `${i ? checks[i - 1].until : 0}–${until} min` : `${checks[i - 1].until}+ min`);
    return h(
      "section",
      { class: "timing" },
      h("h2", {}, `${teamOn(side).name} get better with time`),
      h("p", { class: "small" }, `Mostly through ${champions.join(" and ")}, so ${teamOn(other(side)).name} want to win early. Drafts like this one won:`),
      h("ol", {}, checks.map((check, i) => h("li", { title: `${check.games} games the app had not seen` }, h("b", {}, percent(check.won)), h("small", {}, length(check.until, i))))),
    );
  }

  function afterDraft() {
    const result = game().won_by_first_team;
    const [first, second] = series.teams.map((team) => team.name);
    const wins = series.games.filter((g) => g.won_by_first_team !== null).map((g) => g.won_by_first_team);
    const over = Math.max(wins.filter(Boolean).length, wins.filter((w) => !w).length) > series.best_of / 2;
    const finish = (won) => {
      game().won_by_first_team = won;
      const count = series.games.filter((g) => g.won_by_first_team === won).length;
      if (number === series.games.length - 1 && count <= series.best_of / 2 && series.games.length < series.best_of) {
        series.games.push(newGame(other(game().first_team_side)));
        return goTo(number + 1);
      }
      update();
    };
    return [
      view.timing && timing(view.timing),
      h("h2", {}, over ? "Series decided. Who won this game?" : "Who won this game?"),
      choices("Winner", [[true, first], [false, second]], result, finish),
      h("p", { class: "small" }, "Press a champion to see its lane plan."),
    ];
  }

  async function findSimilar() {
    const slow = setTimeout(() => panel.append(loading("Comparing with every pro game")), 200);
    const [mine, theirs] = game().first_team_side === "blue" ? ["blue", "red"] : ["red", "blue"];
    similar = (await send("pro/similar", { mine: view.draft[mine].picks, theirs: view.draft[theirs].picks })).games;
    clearTimeout(slow);
    drawSimilar(1);
  }

  function drawSimilar(way) {
    const list = h("div", { class: "list" }, similar.map((found) => proGame(found, { compact: true })));
    fill([
      h("header", { class: "turn" }, h("h1", {}, "Played like yours"), h("p", {}, "Marked champions are in your draft too. Open a game to watch it with its turning points.")),
      similar.length ? list : h("p", {}, "No pro game shares two champions with this draft."),
      h("button", { onclick: () => { similar = null; drawPanel(-1); } }, "Back to the draft"),
    ], way);
  }

  function summary() {
    const gain = view.steps.at(-1).blue_chance - view.steps[0].blue_chance;
    if (Math.abs(gain) < 0.01) return "Neither team gained from this draft.";
    return `${teamOn(gain > 0 ? "blue" : "red").name} gained ${Math.abs(gain * 100).toFixed(1)} points from it. Half of professional drafts move the chance by less than 3.`;
  }

  function drawGrid(action) {
    const used = new Set([...game().champions, ...usedBefore(number)]);
    const playedBy = SIDES.map((s) => [s, poolOf(s)]);
    const about = (c) => [`${c.name}: ${points(c.edge)} points lately, ${c.games} games`, ...playedBy.filter(([, pool]) => pool[c.name]).map(([s, pool]) => `${teamOn(s).name}: ${pool[c.name]}`)].join("\n");
    const shown = named(search, state.champions).filter((c) => !role || c.roles.slice(0, 2).includes(role));
    // One button for each champion for as long as the page is open, so typing only sorts them.
    const button = (c) => {
      const found = keep(["grid", c.name], () => h("button", { "aria-label": c.name, onclick: (event) => { search = ""; choose(c.name, event.currentTarget.firstChild); } }, championIcon(c.name, { title: null })));
      found.disabled = used.has(c.name) || !action;
      found.title = about(c);
      found.className = playedBy.filter(([, pool]) => pool[c.name]).map(([s]) => `in-${s}`).join(" ");
      return found;
    };
    grid.replaceChildren(...(shown.length ? shown.map(button) : [h("p", {}, "No champion matches.")]));
  }

  Promise.all([api("plans"), loadPreps()]).then(([answer, mine]) => {
    plans = answer.plans;
    ({ squad, preps } = mine);
    update();
  });
}
