// Shows the page the address asks for.

import { championPage } from "./champion.js";
import { api, h, learnChampions, loading, percent, toast } from "./core.js";
import { draftPage } from "./draft.js";
import { labPage } from "./fight.js";
import { gamePage } from "./game.js";
import { matchupPage } from "./matchup.js";
import { openPalette } from "./palette.js";
import { proPage } from "./pro.js";
import { replaysPage } from "./replays.js";
import { tiersPage } from "./tiers.js";

const PAGES = {
  draft: draftPage,
  matchup: matchupPage,
  champion: championPage,
  tiers: tiersPage,
  pro: proPage,
  fight: labPage,
  replays: replaysPage,
};
const page = document.getElementById("page");
let state;
let leave = () => {};
let visit = 0;

export async function refresh() {
  state = await api("state");
  learnChampions(state.champions, state.patch);
  document.getElementById("status").textContent =
    `Learned from ${state.gamesLearned.toLocaleString("en")} professional games. ` +
    `Picks ${percent(state.accuracy)} of winners before the game.`;
  return state;
}

async function show() {
  leave();
  leave = () => {};
  const mine = ++visit;
  const [, name = "", ...rest] = location.hash.split("/").map(decodeURIComponent);
  const known = name === "game" || name in PAGES ? name : "draft";
  for (const link of document.querySelectorAll(".link")) {
    const from = known !== "game" ? known : state?.replays.some((replay) => replay.game === rest[0]) ? "replays" : "pro";
    const on = link.dataset.page === from;
    link.classList.toggle("on", on);
    if (on) link.setAttribute("aria-current", "page");
    else link.removeAttribute("aria-current");
  }
  page.scrollTop = 0;
  try {
    if (!state || known === "replays") {
      if (!state) page.replaceChildren(h("div", { class: "empty" }, loading("Opening LeagueAnalyst")));
      await refresh();
    }
    const game = known === "game" && (await api(`games/${encodeURIComponent(rest[0])}`));
    if (mine !== visit) return;
    leave = (game ? gamePage(page, game, rest[0], state) : PAGES[known](page, state, rest)) ?? leave;
  } catch (error) {
    if (mine !== visit) return;
    page.replaceChildren(h("div", { class: "empty" }, h("h1", {}, "This page can't be shown"), h("p", {}, error.message)));
  }
}

document.getElementById("find-all").onclick = () => state && openPalette(state);
addEventListener("keydown", (event) => {
  if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === "k" && state) {
    event.preventDefault();
    openPalette(state);
  }
});
addEventListener("hashchange", show);
addEventListener("unhandledrejection", (event) => toast(event.reason?.message ?? "Something went wrong"));
show();
