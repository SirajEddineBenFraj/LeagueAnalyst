// Shows the page the address asks for.

import { championPage } from "./champion.js";
import { api, complete, h, learnChampions, loading, newPage, percent, send, toast } from "./core.js";
import { dataPage } from "./data.js";
import { draftPage } from "./draft.js";
import { slideTab, spot, stage } from "./fx.js";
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
import { travel } from "./travel.js";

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
  data: dataPage,
};
/** How long the old page waits for the new one. After that, the new one opens and shows what it is waiting for. */
const PATIENCE = 900;
const side = document.querySelector(".side");
let page = document.querySelector("main");
let state;
let leave = () => {};
let visit = 0, place = "", trip = null, here;
/** How far each page was scrolled, for when somebody goes back to it. */
const scrolled = new Map();
history.scrollRestoration = "manual";

export async function refresh() {
  state = await api("state");
  // Nothing is downloaded yet, so there is only one page to show.
  if (!state.ready) return state;
  learnChampions(state.champions, state.patch);
  document.getElementById("status").textContent =
    `Learned from ${state.gamesLearned.toLocaleString("en")} professional games. ` +
    `Picks ${percent(state.accuracy)} of winners before the game.`;
  return state;
}

function light(known, id) {
  const from = known !== "game" ? known : state?.replays.some((replay) => replay.game === id) ? "replays" : "pro";
  const before = side.querySelector(".link.on"), now = side.querySelector(`.link[data-page="${from}"]`);
  if (before === now) return;
  before?.classList.remove("on");
  before?.removeAttribute("aria-current");
  now.classList.add("on");
  now.setAttribute("aria-current", "page");
  if (side.scrollWidth > side.clientWidth) now.scrollIntoView({ block: "nearest", inline: "center" });
  slideTab(side, spot(before), now);
}

async function show() {
  const mine = ++visit, wanted = () => mine === visit;
  const [, name = "", ...rest] = location.hash.split("/").map(decodeURIComponent);
  const known = state?.ready === false ? "data" : name === "game" || name in PAGES ? name : "home";
  // Another champion or another opponent is the same kind of place, so it only changes what is inside.
  const next = known === "game" ? `game ${rest[0]}` : known === "prep" ? `prep ${Boolean(rest[0])}` : known;

  trip?.end();
  scrolled.set(here, page.scrollTop || scrollY);
  // Only a place somebody was before has a mark of its own.
  const returned = history.state?.at !== undefined;
  if (!returned) history.replaceState({ at: Date.now() }, "");
  const { at } = history.state;
  leave();
  leave = () => {};
  light(known, rest[0]);

  const old = page, fresh = h("main", {});
  trip = travel(old, fresh, { near: place === next });
  stage.building = true;
  newPage();
  const built = build(fresh, known, rest, wanted);
  await Promise.race([built.then(() => complete(fresh, PATIENCE)), new Promise((resolve) => setTimeout(resolve, PATIENCE))]);
  if (!wanted()) return;
  if (!fresh.childElementCount) fresh.append(h("div", { class: "page" }, loading("One moment")));
  stage.building = false;
  page = fresh;
  place = next;
  here = at;
  document.title = `${side.querySelector(".link.on")?.textContent ?? "Home"}, LeagueAnalyst`;
  const top = returned ? scrolled.get(at) : 0;
  await trip.open({ scrollTo: top });
  if (top) await returnTo(fresh, top);
}

/** A page is still short while something is missing. This waits for it, unless somebody scrolls by hand. */
async function returnTo(shown, top) {
  const hand = new AbortController();
  for (const type of ["wheel", "touchstart", "pointerdown", "keydown"]) addEventListener(type, () => hand.abort(), { signal: hand.signal });
  for (let i = 0; i < 50 && shown.isConnected && !hand.signal.aborted && (shown.scrollTop || scrollY) < top - 1; i++) {
    shown.scrollTop = top;
    window.scrollTo(0, top);
    await new Promise((resolve) => setTimeout(resolve, 100));
  }
  hand.abort();
}

/** Fills a page. It is out of sight until it is complete. */
async function build(fresh, known, rest, wanted) {
  try {
    if (!state || known === "replays") await refresh();
    if (!state.ready) light("data");
    const game = state.ready && known === "game" && (await openGame(fresh, rest[0], wanted));
    if (!wanted()) return;
    leave = (game ? gamePage(fresh, game, rest[0], state) : PAGES[state.ready ? known : "data"](fresh, state, rest)) ?? leave;
  } catch (error) {
    if (!wanted()) return;
    fresh.replaceChildren(h("div", { class: "empty" }, h("h1", {}, "This page can't be shown"), h("p", {}, error.message), h("a", { class: "button primary", href: "#/home" }, "Go to Home")));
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
async function openGame(fresh, name, wanted) {
  const address = `games/${encodeURIComponent(name)}`;
  try {
    return await api(address);
  } catch (error) {
    if (!/not been reviewed|another version/.test(error.message)) throw error;
  }
  fresh.replaceChildren(h("div", { class: "empty" }, loading("Reviewing this game. A professional game takes up to a minute the first time")));
  if (state.replays.some((replay) => replay.game === name)) await send(`games/${encodeURIComponent(`${name}.rofl`)}`, {});
  else {
    const { done } = await send(`pro/${encodeURIComponent(name)}`, {});
    if (!done) await finished(name, wanted);
  }
  return api(address);
}

document.getElementById("find-all").onclick = () => state?.ready && openPalette(state);
addEventListener("keydown", (event) => {
  if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === "k" && state?.ready) {
    event.preventDefault();
    openPalette(state);
  }
});
addEventListener("hashchange", show);
addEventListener("unhandledrejection", (event) => toast(event.reason?.message ?? "Something went wrong"));
show();
