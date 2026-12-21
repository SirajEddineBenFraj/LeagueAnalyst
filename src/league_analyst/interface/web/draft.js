import { banner, card, row, stepChart } from "./board.js";
import { api, championIcon, h, percent, points, ROLES, roleIcon, SIDES, title, toast } from "./core.js";

const STORE = "league-analyst-draft";
const TOTAL = 20;
const fresh = () => ({ teams: { blue: "Gen.G", red: "Bilibili Gaming" }, firstPick: "blue", unavailable: [], champions: [] });

export function draftPage(page, state) {
  const draft = { ...fresh(), ...JSON.parse(localStorage.getItem(STORE) ?? "{}") };
  const rosters = Object.fromEntries(state.teams.map((team) => [team.name, team.players]));
  let role = null, search = "", request = 0;

  const board = h("div", { class: "board" });
  const panel = h("aside", { class: "panel" });
  const grid = h("div", { class: "grid" });
  page.replaceChildren(h("div", { class: "draft" }, board, panel));

  async function update(change = {}) {
    Object.assign(draft, change);
    const mine = ++request;
    const teams = Object.fromEntries(SIDES.map((side) => [side, { name: draft.teams[side], players: rosters[draft.teams[side]] ?? {} }]));
    let view;
    try {
      view = await api("draft", { method: "POST", json: { ...draft, teams } });
    } catch (error) {
      draft.champions.pop();
      return toast(error.message);
    }
    if (mine !== request) return;
    localStorage.setItem(STORE, JSON.stringify(draft));
    drawBoard(view);
    drawPanel(view);
  }

  const choose = (champion) => update({ champions: [...draft.champions, champion] });

  function drawBoard(view) {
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
        return card({
          side, role: place, champion, active,
          player: view.draft[side].players[place],
          number: champion && `Pick ${pick + 1}`,
          change: champion && picks[pick].change,
        });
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
          return h("span", { class: next ? "next" : "", title: ban && `${ban.champion} banned: ${points(ban.change, 2)} points` }, ban && championIcon(ban.champion));
        }),
      );
    };
    const teamSelect = (side) =>
      h(
        "select",
        { "aria-label": `${side} team`, onchange: (event) => update({ teams: { ...draft.teams, [side]: event.target.value } }) },
        ["Unknown team", ...Object.keys(rosters)].map((name) => h("option", { selected: name === draft.teams[side] }, name)),
      );
    const caption = h("p", {}, describe(null));
    function describe(step) {
      if (!step) return `${draft.champions.length} of ${TOTAL} bans and picks`;
      if (!step.move) return `Before the draft: ${percent(step.blue_chance, 1)} for blue`;
      return `${title(step.move.side)} ${step.move.action} ${step.move.champion}: ${points(step.change)} points`;
    }
    const chart = stepChart(view.steps, TOTAL, (step) => (caption.textContent = describe(step)));
    board.replaceChildren(
      row("blue", cards("blue")),
      banner({
        blue: "to win", red: "to win", chance,
        left: [teamSelect("blue"), bans("blue")],
        right: [teamSelect("red"), bans("red")],
        middle: [chart, caption],
      }),
      row("red", cards("red")),
    );
  }

  function drawPanel(view) {
    const { next_action: action, next_side: side } = view;
    const head = action
      ? h("header", { class: `turn ${side}` }, h("h1", {}, `${title(side)} ${action}s`), h("p", {}, action === "ban" ? "Best bans are champions the other team would gain most from." : "Best picks add the most to the win chance right now."))
      : h("header", { class: "turn" }, h("h1", {}, "Draft complete"), h("p", {}, summary(view)));
    const suggestions = h(
      "ol",
      { class: "suggestions" },
      view.suggestions.map((option) =>
        h(
          "li",
          {},
          h(
            "button",
            { onclick: () => choose(option.champion) },
            championIcon(option.champion),
            h("span", {}, h("strong", {}, option.champion), h("small", {}, `${title(option.role)} · ${option.games || "no"} games by ${action === "ban" ? "their" : "this"} player`)),
            h("b", { class: option.gain >= 0 ? "up" : "down" }, points(option.gain, action === "ban" ? 2 : 1)),
          ),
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
    const last = draft.champions.length === 0;
    panel.replaceChildren(
      head,
      ...(action ? [suggestions, h("div", { class: "find" }, field, filters), grid] : []),
      h(
        "footer",
        {},
        h("button", { disabled: last, onclick: () => update({ champions: draft.champions.slice(0, -1) }) }, "Undo"),
        h("button", { disabled: last, onclick: () => update({ champions: [] }) }, "Restart"),
        h("button", { onclick: () => update({ firstPick: draft.firstPick === "blue" ? "red" : "blue", champions: [] }) }, `First pick: ${draft.firstPick}`),
        !action && h("button", { class: "primary", onclick: nextGame }, "Next game, fearless"),
        draft.unavailable.length > 0 && h("button", { onclick: () => update({ unavailable: [], champions: [] }) }, `Clear ${draft.unavailable.length} used champions`),
      ),
    );
    drawGrid(action);
  }

  function nextGame() {
    const picks = [...document.querySelectorAll(".card strong")].map((name) => name.textContent);
    update({ unavailable: [...draft.unavailable, ...picks], champions: [] });
  }

  function summary(view) {
    const [start, end] = [view.steps[0].blue_chance, view.steps.at(-1).blue_chance];
    const gain = end - start;
    if (Math.abs(gain) < 0.01) return "Neither team gained from this draft.";
    return `${draft.teams[gain > 0 ? "blue" : "red"]} gained ${Math.abs(gain * 100).toFixed(1)} points from it. Half of professional drafts move the chance by less than 3.`;
  }

  function drawGrid(action) {
    const used = new Set([...draft.champions, ...draft.unavailable]);
    const shown = state.champions.filter(
      (c) => c.name.toLowerCase().includes(search.trim().toLowerCase()) && (!role || c.roles.slice(0, 2).includes(role)),
    );
    grid.replaceChildren(
      ...(shown.length
        ? shown.map((c) =>
            h("button", { disabled: used.has(c.name) || !action, title: `${c.name}: ${points(c.edge)} points lately, ${c.games} games`, onclick: () => { search = ""; choose(c.name); } }, championIcon(c.name)),
          )
        : [h("p", {}, "No champion matches.")]),
    );
  }

  update();
}
