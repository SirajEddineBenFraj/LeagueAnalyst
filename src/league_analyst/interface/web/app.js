import { api, h, learnChampions, percent, toast } from "./core.js";
import { draftPage } from "./draft.js";
import { gamePage } from "./game.js";
import { replaysPage } from "./replays.js";

const page = document.getElementById("page");
let state;
let leave = () => {};

export async function refresh() {
  state = await api("state");
  learnChampions(state.champions);
  document.getElementById("status").textContent =
    `Learned from ${state.gamesLearned.toLocaleString("en")} professional games. ` +
    `Picks ${percent(state.accuracy)} of winners before the game.`;
}

async function show() {
  leave();
  leave = () => {};
  const [, name = "draft", id] = location.hash.split("/");
  for (const link of document.querySelectorAll(".link"))
    link.classList.toggle("on", link.dataset.page === (name === "game" ? "replays" : name));
  try {
    if (!state || name === "replays") await refresh();
    if (name === "game") {
      const game = await api(`games/${id}`);
      leave = gamePage(page, game, decodeURIComponent(id), state) ?? leave;
    } else if (name === "replays") replaysPage(page, state);
    else draftPage(page, state);
  } catch (error) {
    page.replaceChildren(h("div", { class: "empty" }, h("h1", {}, "This page can't be shown"), h("p", {}, error.message)));
  }
}

addEventListener("hashchange", show);
addEventListener("unhandledrejection", (event) => toast(event.reason?.message ?? "Something went wrong"));
show();
