// Every professional game: search it, open it, and watch it with its analysis.

import { api, championIcon, h, poll, SIDES } from "./core.js";
import { inView, settle } from "./fx.js";

/** Waits for work in the background, and says how it ended. */
export async function finished(name, stillWanted = () => true) {
  let done = false;
  const read = (job) => {
    if (job.error) throw new Error(job.error);
    done = job.done;
  };
  await poll((options) => api(`jobs/${encodeURIComponent(name)}`, options), read, stillWanted);
  return done;
}

export function proGame(game, { compact } = {}) {
  const same = new Set([...(game.allies ?? []), ...(game.enemies ?? [])]);
  const team = (side) => {
    const { name, picks } = game.teams[side];
    return h(
      "span",
      { class: `team${game.winner === side ? "" : " lost-side"}` },
      h("strong", {}, name),
      h("span", { class: "lineup" }, Object.values(picks).map((champion) => championIcon(champion, { class: same.has(champion) ? "same" : null }))),
    );
  };
  const kills = SIDES.map((side) => game.teams[side].kills);
  return h(
    "a",
    { class: `tile pro-game${compact ? " compact" : ""}`, href: `#/game/${encodeURIComponent(game.id)}`, "aria-label": `${game.teams.blue.name} against ${game.teams.red.name}, ${game.league}, ${game.playedAt}` },
    team("blue"),
    h("span", { class: "middle" }, h("b", {}, kills.join(" : ")), h("small", {}, `${game.league} game ${game.number}`), h("small", {}, `${game.playedAt}${game.hasTimeline ? "" : ", no map"}`)),
    team("red"),
  );
}

export function proPage(page, state, [words = ""]) {
  let request = 0, typing, shown = new Map();
  const list = h("div", { class: "pro-list dim" });
  const field = h("input", { type: "search", value: words, placeholder: "Teams, players, champions or an event, like “T1 Faker Azir WLDs”", "aria-label": "Search pro games", style: "width:min(560px,100%)", oninput: () => { clearTimeout(typing); typing = setTimeout(search, 90); } });
  const about = h("p", {}, "Loading the library");

  async function search() {
    const mine = ++request;
    const { games, total } = await api(`pro?search=${encodeURIComponent(field.value)}`);
    if (mine !== request) return;
    about.textContent = `${total.toLocaleString("en")} games. Open one to watch its broadcast with every turning point marked. LPL games have a draft but no map, because Riot doesn't share their data.`;
    const fresh = games.filter((game) => !shown.has(game.id));
    shown = new Map(games.map((game) => [game.id, shown.get(game.id) ?? proGame(game)]));
    list.replaceChildren(...(games.length ? shown.values() : [h("p", { class: "soft" }, "No game has all of these words.")]));
    settle(fresh.map((game) => shown.get(game.id)).filter(inView));
  }

  page.replaceChildren(
    h(
      "div",
      { class: "page" },
      h("header", {}, h("h1", { class: "big" }, "Pro games"), about),
      field,
      list,
      h("p", { class: "small" }, "Game data and broadcast links come from Leaguepedia, under CC BY-SA 3.0. Results come from Oracle's Elixir."),
    ),
  );
  search();
}
