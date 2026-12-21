// Shows the page the address asks for.

import { championPage } from "./champion.js";
import { api, h, learnChampions, loading, percent, send, toast } from "./core.js";
import { draftPage } from "./draft.js";
import { gamePage } from "./game.js";
import { homePage } from "./home.js";
import { labPage } from "./lab.js";
import { matchupPage } from "./matchup.js";
import { openPalette } from "./palette.js";
import { playbookPage } from "./playbook.js";
import { prepPage } from "./prep.js";
import { activeId, loadPreps, whenText } from "./preps.js";
import { finished, proPage } from "./pro.js";
import { replaysPage } from "./replays.js";
import { teamPage } from "./team.js";
import { tiersPage } from "./tiers.js";

const PAGES = {
  home: homePage,
  prep: prepPage,
  team: teamPage,
  playbook: playbookPage,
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
  const known = name === "game" || name in PAGES ? name : "home";
  for (const link of document.querySelectorAll(".link")) {
    const from = known !== "game" ? known : state?.replays.some((replay) => replay.game === rest[0]) ? "replays" : "pro";
    const on = link.dataset.page === from;
    link.classList.toggle("on", on);
    if (on) {
      link.setAttribute("aria-current", "page");
      link.scrollIntoView({ block: "nearest", inline: "center" });
    } else link.removeAttribute("aria-current");
  }
  page.scrollTop = 0;
  try {
    if (!state || known === "replays") {
      if (!state) page.replaceChildren(h("div", { class: "empty" }, loading("Opening LeagueAnalyst")));
      await refresh();
    }
    const game = known === "game" && (await openGame(rest[0], () => mine === visit));
    if (mine !== visit) return;
    leave = (game ? gamePage(page, game, rest[0], state) : PAGES[known](page, state, rest)) ?? leave;
  } catch (error) {
    if (mine !== visit) return;
    page.replaceChildren(h("div", { class: "empty" }, h("h1", {}, "This page can't be shown"), h("p", {}, error.message)));
  }
}

/** The opponent you are preparing for stays one press away on every page. */
async function showOpponent() {
  const { preps } = await loadPreps();
  const prep = preps[activeId()];
  const link = document.getElementById("opponent");
  link.hidden = !prep;
  if (!prep) return;
  link.href = `#/prep/${activeId()}`;
  link.dataset.short = prep.opponent.slice(0, 3);
  link.replaceChildren(h("small", {}, whenText(prep.day)), h("strong", {}, prep.opponent));
}
addEventListener("prepchange", showOpponent);
showOpponent();

/** Reviews a game first when it has no review, or one by an older version of the app. */
async function openGame(name, wanted) {
  const address = `games/${encodeURIComponent(name)}`;
  try {
    return await api(address);
  } catch (error) {
    if (!/not been reviewed|another version/.test(error.message)) throw error;
  }
  page.replaceChildren(h("div", { class: "empty" }, loading("Reviewing this game. A professional game takes up to a minute the first time")));
  if (state.replays.some((replay) => replay.game === name)) await send(`games/${encodeURIComponent(`${name}.rofl`)}`, {});
  else {
    const { done } = await send(`pro/${encodeURIComponent(name)}`, {});
    if (!done) await finished(name, wanted);
  }
  return api(address);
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
