// A reviewed game: its header, and tabs for the map, players, draft and decisions.

import { banner, finishedBoard, row } from "./board.js";
import { championIcon, h, mmss, percent, points, roleIcon, send, SIDES, toast } from "./core.js";
import { fightsView } from "./fight.js";
import { exchange, slideTab, spot } from "./fx.js";
import { mapView, screenView } from "./mapview.js";
import { findingView } from "./moments.js";
import { finished } from "./pro.js";

const STATS = {
  cs: ["CS a minute", 1],
  gold: ["Gold a minute", 0],
  damage: ["Damage a minute", 0],
  vision: ["Vision score a minute", 1],
  deaths: ["Deaths a minute", 2],
};
const WEAK = 0.25;

export function gamePage(page, game, name, state) {
  const own = state.replays.find((replay) => replay.game === name);
  const mine = own?.me?.champion;
  const expired = own?.patch && state.leaguePatch && own.patch !== state.leaguePatch;
  const teams = { blue: game.draft.blue.team, red: game.draft.red.team };
  const hasMap = game.timeline.length > 1;
  const last = game.timeline.at(-1);
  const kills = SIDES.map((side) =>
    last ? last[side].kills : game.players.filter((p) => p.result.side === side).reduce((sum, p) => sum + p.result.kills, 0),
  );
  const views = {
    ...(hasMap && { map: [game.vod || game.video ? "Watch" : "Map", () => mapView(game, teams, mine, name)] }),
    ...(!hasMap && game.vod && { map: ["Watch", () => screenView(game)] }),
    ...(game.fights.length && { fights: ["Fights", () => fightsView(game, teams, mine, jump)] }),
    ...(game.players.length && { players: ["Players", () => playersView(game, mine, hasMap && jump)] }),
    draft: ["Draft", () => draftView(game, teams, mine)],
    ...(hasMap && { decisions: ["Decisions", () => decisionsView(game, teams, jump)] }),
  };
  const body = h("div", { class: "view" });
  const tabs = h("div", { class: "choices", role: "tablist" });
  let stop = () => {}, clockNow = () => 0;

  function open(key, clock) {
    stop();
    const all = [...tabs.children], before = all.find((tab) => tab.matches('[aria-selected="true"]')), now = all.find((tab) => tab.dataset.view === key);
    for (const tab of all) tab.setAttribute("aria-selected", String(tab === now));
    if (before && before !== now) slideTab(tabs, spot(before), now);
    const view = views[key][1]();
    stop = view.stop ?? (() => {});
    clockNow = view.clock ?? clockNow;
    exchange(body, [view.node], { side: before && all.indexOf(now) < all.indexOf(before) ? -1 : 1, parts: () => [...view.node.children] });
    if (clock !== undefined) view.seek(clock);
  }
  const jump = (clock) => open("map", clock);

  /** League plays the replay with the camera on you, which shows more than any recording. */
  async function watchInLeague(event) {
    const button = event.currentTarget;
    button.disabled = true;
    button.textContent = "Opening League…";
    const me = game.players.find((player) => player.result.champion === mine)?.result.name;
    try {
      const { job } = await send(`league/${encodeURIComponent(name)}`, { second: Math.max(0, clockNow() - 10), player: me });
      await finished(job);
    } catch (error) {
      toast(error.message);
    }
    button.disabled = false;
    button.textContent = "Watch in League";
  }

  tabs.append(
    ...Object.entries(views).map(([key, [label]]) =>
      h("button", { role: "tab", "data-view": key, onclick: () => open(key) }, label),
    ),
  );
  const facts = [last && mmss(last.clock), game.winner && `${teams[game.winner]} won`].filter(Boolean);
  page.replaceChildren(
    h(
      "div",
      { class: "game" },
      h(
        "header",
        { class: "top" },
        h("h2", {}, teams.blue, h("b", {}, h("span", { class: "blue-ink" }, kills[0]), " : ", h("span", { class: "red-ink" }, kills[1])), teams.red),
        h("p", {}, facts.join(", ")),
        tabs,
        expired && h("small", {}, `From patch ${own.patch}. League only plays replays of its own patch, ${state.leaguePatch}`),
        own && !expired && h("button", { title: "Plays this replay in League, from this moment and with the camera on you", onclick: watchInLeague }, "Watch in League"),
      ),
      game.note && h("p", { class: "hint" }, game.note),
      body,
    ),
  );
  open(Object.keys(views)[0]);
  return () => stop();
}

function playersView(game, mine, jump) {
  const node = h("div", { class: "players-view" });

  function show(shown) {
    const list = (side) =>
      h(
        "section",
        { class: `roster ${side}` },
        game.players.filter((player) => player.result.side === side).map((player) => playerButton(player, player === shown)),
      );
    node.replaceChildren(h("div", { class: "rosters" }, list("blue"), list("red")), playerReport(shown, mine, jump));
  }

  function playerButton(player, pressed) {
    const { result, impact } = player;
    const isMe = result.champion === mine;
    return h(
      "button",
      { class: `player${isMe ? " mine" : ""}`, "aria-pressed": String(pressed), onclick: () => show(player) },
      championIcon(result.champion),
      h("span", {}, h("strong", {}, result.champion), h("small", {}, isMe ? "You" : result.name)),
      h(
        "span",
        {},
        h("b", {}, `${result.kills}/${result.deaths}/${result.assists}`),
        impact !== null && h("small", { title: "Win chance added by kills and assists, minus what deaths cost" }, `${points(impact, 0)} impact`),
      ),
    );
  }

  show(game.players.find((player) => player.result.champion === mine) ?? game.players[0]);
  return { node };
}

function playerReport({ result, advice, comparisons, deaths }, mine, jump) {
  const who = result.champion === mine ? "You" : result.name;
  return h(
    "section",
    { class: "report" },
    h(
      "header",
      {},
      roleIcon(result.role),
      h("h1", {}, `${who} on ${result.champion}`),
      h("p", {}, `${result.kills} / ${result.deaths} / ${result.assists}, ${result.won ? "won" : "lost"}`),
    ),
    h("h2", {}, "What to work on first"),
    advice.length
      ? h("ol", { class: "advice" }, advice.map((tip) => h("li", {}, tip)))
      : h("p", {}, "No clear weak spot. Every number is within the normal range for professionals."),
    h("h2", {}, `Compared with professional ${result.role} players`),
    h("div", { class: "compare" }, comparisons.map(comparison), h("p", {}, "Left is the weakest professional games, and right is the strongest.")),
    deaths.length > 0 && h("h2", {}, "Costliest deaths"),
    deaths.length > 0 &&
      h(
        "div",
        { class: "deaths" },
        deaths.slice(0, 5).map((death) =>
          h(
            "button",
            { onclick: () => jump(death.clock - 8) },
            h("time", {}, mmss(death.clock)),
            h("span", {}, `${death.place}${death.alone ? ", with no teammate near" : ""}`),
            h("b", {}, points(-death.cost)),
          ),
        ),
      ),
  );
}

function comparison({ stat, value, typical, percentile }) {
  const [label, digits] = STATS[stat];
  return h(
    "div",
    {},
    h("span", {}, label),
    h("b", {}, value.toFixed(digits)),
    h(
      "i",
      { title: `Better than ${percent(percentile)} of professional games` },
      h("em", { class: percentile < WEAK ? "weak" : "", style: `left:${percentile * 100}%` }),
    ),
    h("small", {}, `pro median ${typical.toFixed(digits)}`),
  );
}

function draftView(game, teams, mine) {
  const { draft } = game;
  const [blue, red] = finishedBoard(game, mine);
  const edge = draft.blue_draft_edge;
  const verdict =
    Math.abs(edge) < 0.01
      ? "Even draft"
      : `${teams[edge > 0 ? "blue" : "red"]} won the draft by ${Math.abs(edge * 100).toFixed(1)} points`;
  const bans = (side) =>
    h("div", { class: "bans" }, (game.bans[side] ?? []).map((champion) => h("span", { title: `${champion} banned` }, championIcon(champion))));
  const pairs = (side) =>
    h(
      "div",
      { class: "pairs" },
      h("h3", {}, `${teams[side]}: best and worst pair`),
      [draft[side].synergies[0], draft[side].synergies.at(-1)].map(({ champions, edge: pairEdge }) =>
        h(
          "p",
          {},
          champions.map((champion) => championIcon(champion)),
          h("span", {}, champions.join(" + ")),
          h("b", { class: pairEdge.value >= 0 ? "up" : "down" }, points(pairEdge.value)),
        ),
      ),
    );
  const node = h(
    "div",
    { class: "draft finished" },
    h(
      "div",
      { class: "board" },
      row("blue", blue),
      banner({
        blue: "to win",
        red: "to win",
        chance: draft.blue_win_probability,
        left: [h("strong", {}, teams.blue), bans("blue")],
        right: [h("strong", {}, teams.red), bans("red")],
        middle: h("p", {}, verdict),
      }),
      row("red", red),
    ),
    h(
      "aside",
      { class: "panel" },
      h("h1", {}, "Lane matchups"),
      h("div", { class: "lanes" }, draft.matchups.map(lane)),
      pairs("blue"),
      pairs("red"),
      h("p", { class: "small" }, "Points of win chance above what the teams were expected to get, from professional games."),
    ),
  );
  return { node };
}

function lane({ blue, red, edge }) {
  const side = edge.value >= 0 ? "blue" : "red";
  const text = edge.games
    ? `${points(Math.abs(edge.value))} for ${side === "blue" ? blue : red}, ${edge.games} games`
    : "Never met in professional play";
  return h(
    "div",
    {},
    championIcon(blue),
    h("i", {}, h("em", { class: side, style: `width:${Math.min(50, Math.abs(edge.value) * 600)}%` })),
    championIcon(red),
    h("small", {}, text),
  );
}

function decisionsView(game, teams, jump) {
  const list = h("div", { class: "cards" });
  const filters = { side: "", verdict: "" };

  function show() {
    const shown = game.findings.filter(
      (finding) => (!filters.side || finding.side === filters.side) && (!filters.verdict || finding.verdict === filters.verdict),
    );
    list.replaceChildren(
      ...(shown.length
        ? shown.map((finding) => findingView(finding, teams, () => jump(finding.clock - 3)))
        : [h("p", {}, "No decisions match.")]),
    );
  }

  const filter = (name, label, options) =>
    h(
      "select",
      { "aria-label": label, onchange: (event) => { filters[name] = event.target.value; show(); } },
      options.map(([value, text]) => h("option", { value }, text)),
    );
  show();
  const node = h(
    "div",
    { class: "decisions" },
    h(
      "header",
      {},
      filter("side", "Team", [["", "Both teams"], ["blue", teams.blue], ["red", teams.red]]),
      filter("verdict", "Kind of decision", [["", "All decisions"], ["questionable", "Questionable"], ["good", "Good"]]),
    ),
    list,
  );
  return { node };
}
