// The app's own data: how new it is, how often it is right, and getting the newest games.

import { refresh } from "./app.js";
import { api, choices, h, loading, percent, s, send, toast } from "./core.js";
import { exchange } from "./fx.js";

const FOLDER = "https://drive.google.com/drive/folders/1gLSw0RLjBbtaNy0dgnGQDAZOHIgCe-HH";
const ASK_AGAIN = 1000;
const day = (text) => new Date(`${text}T12:00`).toLocaleDateString("en-GB", { day: "numeric", month: "long", year: "numeric" });
const many = (number) => number.toLocaleString("en");
let following = false;

/** Tells every page how the update is going, and brings in what it learned. */
async function follow() {
  if (following) return;
  following = true;
  try {
    for (;;) {
      const { update } = await api("data", { late: true });
      dispatchEvent(new CustomEvent("dataupdate", { detail: update }));
      if (update.done) {
        // Also after a refusal, because a new patch can arrive without new games.
        const { gamesLearned, newest } = await refresh();
        if (update.error) return;
        dispatchEvent(new CustomEvent("dataready"));
        return toast(`Ready: ${many(gamesLearned)} games, up to ${day(newest)}`);
      }
      await new Promise((resolve) => setTimeout(resolve, ASK_AGAIN));
    }
  } finally {
    following = false;
  }
}

export function dataPage(page) {
  const body = h("div", { class: "page data" });
  const status = h("div", { class: "stack progress-of" });
  const start = h("button", { class: "primary", onclick: () => run(true) }, "Get the newest games");
  const picker = h("input", { type: "file", accept: ".csv", hidden: true, onchange: () => add(picker.files[0]) });
  const choose = h("button", { onclick: () => picker.click() }, "Add a match file");
  page.replaceChildren(body);

  const fights = h("button", { onclick: () => run(true, "data/fights") }, "Learn fights");

  async function run(games, what = "data") {
    show({ done: false, step: "Starting" });
    await send(what, { games }, { late: true });
    follow().catch((error) => show({ done: true, error: error.message }));
  }

  async function add(file) {
    if (!file) return;
    show({ done: false, step: `Adding ${file.name}` });
    try {
      await api(`data/${encodeURIComponent(file.name)}`, { method: "PUT", body: file, late: true });
      await run(false);
    } catch (error) {
      show({ done: true, error: error.message });
    }
    picker.value = "";
  }

  function show(update) {
    const busy = Boolean(update && !update.done);
    start.disabled = choose.disabled = fights.disabled = busy;
    const said = busy ? update.step || "Starting" : update?.error;
    if (status.dataset.said === String(said)) return;
    status.dataset.said = said;
    status.replaceChildren(...(busy ? [loading(said), h("p", { class: "small" }, "You can use the rest of the app meanwhile.")] : said ? [h("p", { class: "hint", role: "alert" }, said)] : []));
  }

  const byHand = () =>
    h(
      "section",
      { class: "tile stack" },
      h("h2", {}, "If the download is refused"),
      h("p", { class: "soft" }, "Google often refuses to give these files to an app. Your browser is usually still allowed when you are signed in to Google. Save the file of this year, and add it here."),
      h("div", { class: "bar-row" }, h("a", { class: "button", href: FOLDER, target: "_blank", rel: "noopener" }, "Open the folder"), choose, picker),
    );

  function draw(data) {
    const { ready, update } = data;
    if (!ready) {
      start.textContent = "Set up LeagueAnalyst";
      body.replaceChildren(
        h("header", {}, h("h1", { class: "big" }, "Welcome"), h("p", {}, "LeagueAnalyst learns from every professional game of the last two years. Setting it up downloads about 170 MB and takes a few minutes. You only do this once.")),
        h("div", { class: "split" }, h("section", { class: "tile stack" }, h("h2", {}, "Get everything it needs"), h("p", { class: "soft" }, "Match data from Oracle's Elixir, and champions and items from Riot."), h("div", { class: "bar-row" }, start), status), byHand()),
      );
    } else {
      start.textContent = "Get the newest games";
      body.replaceChildren(
        h("header", {}, h("h1", {}, "Data and accuracy"), h("p", {}, "What the app learned from, and how often it turned out to be right. Every number here comes from games it had not seen.")),
        h(
          "div",
          { class: "split" },
          h(
            "section",
            { class: "tile stack" },
            h("div", {}, h("small", {}, "Newest game"), h("h2", { class: "newest" }, data.newest ? day(data.newest) : "Unknown")),
            h("p", { class: "soft" }, `${many(data.games)} professional games from ${data.years.join(" and ") || "earlier files"}. Teams change every split, so get new games before you prepare for somebody.`),
            h("div", { class: "bar-row" }, start),
            status,
          ),
          byHand(),
        ),
        h("section", { class: "stack" }, h("h2", {}, "How often it is right"), h("div", { class: "steps-grid" }, rights(data, fights))),
        trust(data),
      );
    }
    show(update);
  }

  const draws = async () => draw(await api("data"));
  const onUpdate = ({ detail }) => show(detail);
  addEventListener("dataupdate", onUpdate);
  addEventListener("dataready", draws);
  api("data").then((data) => {
    draw(data);
    if (data.update && !data.update.done) follow();
  });
  return () => {
    removeEventListener("dataupdate", onUpdate);
    removeEventListener("dataready", draws);
  };
}

function rights({ before, during, fights, habits }, learnFights) {
  const card = (name, share, about) => h("div", { class: "tile figure" }, h("small", {}, name), h("b", {}, percent(share)), h("p", {}, about));
  return [
    card("Who wins, before the game", before.accuracy, `From teams, players and draft, in ${many(before.games)} games. A coin gets 50%, and upsets keep everybody far from 100%.`),
    card("Who wins, during the game", during.accuracy, `From the gold lead at 10 to 25 minutes, checked ${many(during.games)} times.`),
    habits.drafts > 0 && card("The next pick", habits.picks, `The real pick was among its first five guesses, in ${many(habits.drafts)} drafts. Guessing what is popular gets about 43%.`),
    habits.drafts > 0 && card("The next ban", habits.bans, "The real ban was among its first five guesses. Guessing what is popular gets about 36%."),
    fights
      ? card("Who wins a fight", fights.accuracy, `From positions, health, levels and items, in ${many(fights.games)} fights.`)
      : h("div", { class: "tile" }, h("small", {}, "Who wins a fight"), learnFights, h("p", {}, "Not learned yet, so games and the fight lab show no odds. It collects 900 games (about 80 MB) in eight minutes.")),
  ].filter(Boolean);
}

/** Does it happen 70% of the time when the app says 70%? */
function trust({ before, during }) {
  if (!before.promises.length) return h("p", { class: "soft" }, "Get the newest games once to see how far you can trust each percentage.");
  const box = h("div", { class: "trust" });
  const show = (promises, way) => {
    const nodes = [promiseChart(promises), promiseTable(promises)];
    if (way) exchange(box, nodes, { side: way });
    else box.replaceChildren(...nodes);
  };
  show(before.promises);
  return h(
    "section",
    { class: "tile stack" },
    h("div", { class: "bar-row" }, h("h2", {}, "When it says 70%, does it happen 70% of the time?"), choices("Which prediction", [["before", "Before"], ["during", "During"]], "before", (key, way) => show((key === "before" ? before : during).promises, way))),
    h("p", { class: "soft" }, "Each square is a group of games with about the same chance. On the line, the app was exactly as sure as it should be. Above it, the team won more often than the app said. Small groups jump around more."),
    box,
  );
}

const SIZE = 400, LEFT = 46, BASE = 34, EDGE = 20;
function promiseChart(promises) {
  const x = (share) => LEFT + share * (SIZE - LEFT - EDGE), y = (share) => SIZE - BASE - share * (SIZE - BASE - EDGE);
  const tip = h("p", { class: "tip-line", "aria-hidden": "true" }, "Point at a square to see its games");
  const tell = (p) => (tip.textContent = p ? `It said ${percent(p.said)}. Blue won ${percent(p.happened)} of these ${many(p.games)}` : "Point at a square to see its games");
  const ticks = [0, 0.25, 0.5, 0.75, 1];
  const chart = s(
    "svg",
    { viewBox: `0 0 ${SIZE} ${SIZE}`, role: "img", "aria-label": "What the app said against what happened. The table has the same numbers." },
    ticks.flatMap((share) => [
      s("line", { class: "rule", x1: LEFT, x2: SIZE - EDGE, y1: y(share), y2: y(share) }),
      s("text", { x: LEFT - 8, y: y(share) + 4, "text-anchor": "end" }, percent(share)),
      s("text", { x: x(share), y: SIZE - BASE + 18, "text-anchor": "middle" }, percent(share)),
    ]),
    s("line", { class: "perfect", x1: x(0), y1: y(0), x2: x(1), y2: y(1) }),
    promises.map((p) => s("g", { onmouseenter: () => tell(p), onmouseleave: () => tell(null) }, s("rect", { class: "hit", x: x(p.said) - 16, y: y(p.happened) - 16, width: 32, height: 32 }), s("rect", { class: "square", x: x(p.said) - 5.5, y: y(p.happened) - 5.5, width: 11, height: 11 }))),
  );
  return h("figure", {}, h("figcaption", {}, "Up: how often it happened. Right: what the app said."), chart, tip);
}

const promiseTable = (promises) =>
  h(
    "table",
    {},
    h("thead", {}, h("tr", {}, ["It said", "It happened", "Times"].map((name) => h("th", { scope: "col" }, name)))),
    h("tbody", {}, promises.map((p) => h("tr", {}, [percent(p.said), percent(p.happened), many(p.games)].map((text) => h("td", {}, text))))),
  );
