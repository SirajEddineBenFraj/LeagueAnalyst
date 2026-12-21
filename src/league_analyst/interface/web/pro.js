// Every professional game: search it, open it, and watch it with its analysis.

import { api, championIcon, h, loading, send, SIDES, toast } from "./core.js";
import { revealAll } from "./fx.js";

const CHECK_EVERY = 900;

/** Waits for work in the background, and says how it ended. */
export async function finished(name, stillWanted = () => true) {
  for (;;) {
    await new Promise((resolve) => setTimeout(resolve, CHECK_EVERY));
    if (!stillWanted()) return false;
    const job = await api(`jobs/${encodeURIComponent(name)}`);
    if (job.error) throw new Error(job.error);
    if (job.done) return true;
  }
}

async function open(button, id) {
  const before = [...button.childNodes];
  button.disabled = true;
  button.replaceChildren(loading("Getting the game and its broadcast"));
  try {
    const { done } = await send(`pro/${encodeURIComponent(id)}`, {});
    if (done || (await finished(id, () => button.isConnected))) location.hash = `#/game/${encodeURIComponent(id)}`;
  } catch (error) {
    toast(error.message);
    button.disabled = false;
    button.replaceChildren(...before);
  }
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
    "button",
    { class: "tile pro-game", style: compact ? "grid-template-columns:1fr" : null, "aria-label": `${game.teams.blue.name} against ${game.teams.red.name}, ${game.league}, ${game.playedAt}`, onclick: (event) => open(event.currentTarget, game.id) },
    team("blue"),
    h("span", { class: "middle" }, h("b", {}, kills.join(" : ")), h("small", {}, `${game.league} game ${game.number}`), h("small", {}, `${game.playedAt}${game.hasTimeline ? "" : ", no map"}`)),
    team("red"),
  );
}

export function proPage(page, state, [words = ""]) {
  let request = 0, typing;
  const list = h("div", { class: "pro-list dim" });
  const field = h("input", { type: "search", value: words, placeholder: "Teams, players, champions or an event, like “T1 Faker Azir WLDs”", "aria-label": "Search pro games", style: "width:min(560px,100%)", oninput: () => { clearTimeout(typing); typing = setTimeout(search, 180); } });
  const about = h("p", {}, "Loading the library");

  async function search() {
    const mine = ++request;
    const { games, total } = await api(`pro?search=${encodeURIComponent(field.value)}`);
    if (mine !== request) return;
    about.textContent = `${total.toLocaleString("en")} games. Open one to watch its broadcast with every turning point marked. LPL games have a draft but no map, because Riot doesn't share their data.`;
    list.replaceChildren(...(games.length ? games.map((game) => proGame(game)) : [h("p", {}, "No game has all of these words.")]));
    revealAll([...list.children].slice(0, 12));
  }

  page.replaceChildren(
    h(
      "div",
      { class: "page" },
      h("header", {}, h("h1", { class: "big melt" }, "Pro games"), about),
      field,
      list,
      h("p", { class: "small" }, "Game data and broadcast links come from Leaguepedia, under CC BY-SA 3.0. Results come from Oracle's Elixir."),
    ),
  );
  search();
}
