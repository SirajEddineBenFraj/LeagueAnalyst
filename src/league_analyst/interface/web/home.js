// The first page: the next match and how ready you are, your team, and the way to everything else.

import { api, art, championIcon, h, percent, ROLES, roleIcon } from "./core.js";
import { reveal, settle } from "./fx.js";
import { activeId, daysUntil, inOrder, loadPreps, newPrepForm, openPlan, setActive, STEPS, whenText } from "./preps.js";

const TOOLS = [
  ["draft", "Draft room", "Plan a whole series, or draft against someone online"],
  ["playbook", "Playbook", "Draw plays on the map, step by step"],
  ["matchup", "Matchups", "How a lane is won, and pro games to watch"],
  ["champion", "Builds", "What to build, and what to buy right now"],
  ["pro", "Pro games", "21,000 games with their broadcast"],
  ["fight", "Fight lab", "Could we win this fight?"],
  ["tiers", "Tier lists", "What wins now, and your own lists"],
  ["replays", "My games", "Review your replays and find what to fix"],
];

export function homePage(page, state) {
  const top = h("div", { class: "home-top" });
  const others = h("section", { class: "stack" });
  const meta = h("section", { class: "stack" });
  const tools = h("div", { class: "tools dim" }, TOOLS.map(([address, name, about]) => h("a", { class: "tile tool", href: `#/${address}` }, h("strong", {}, name), h("span", {}, about))));

  page.replaceChildren(h("div", { class: "page home" }, top, others, h("section", { class: "stack" }, h("h2", {}, "Everything else"), tools), meta));

  loadPreps().then(({ preps, squad }) => {
    const order = inOrder(preps);
    const next = order.find(([, prep]) => (daysUntil(prep.day) ?? 0) >= 0) ?? null;
    top.replaceChildren(next ? nextMatch(...next) : welcome(), teamCard(squad));
    const rest = order.filter(([id]) => id !== next?.[0]);
    if (next)
      others.replaceChildren(
        h("div", { class: "bar-row" }, h("h2", {}, rest.length ? "Other opponents" : "Playing someone else too?")),
        h("div", { class: "opponent-list dim" }, rest.map(([id, prep]) => opponentCard(id, prep))),
        newPrepForm(state, (id) => (location.hash = `#/prep/${id}`)),
      );
    reveal(top.firstChild, { duration: 320 });
    settle(tools.children);
  });

  function nextMatch(id, prep) {
    if (!activeId()) setActive(id);
    const open = STEPS.filter(([step]) => !prep.done.includes(step));
    const card = h(
      "section",
      { class: "next-match" },
      h("p", { class: "when" }, `${whenText(prep.day)}, best of ${prep.best_of}`),
      h("h1", { class: "big" }, prep.opponent),
      h("div", { class: "progress", role: "img", "aria-label": `${prep.done.length} of ${STEPS.length} steps done` }, STEPS.map(([step, name]) => h("span", { class: prep.done.includes(step) ? "done" : "" }, name))),
      h(
        "div",
        { class: "bar-row" },
        h("a", { class: "button primary", href: `#/prep/${id}` }, open.length ? `Continue: ${open[0][1].toLowerCase()}` : "Open the prep"),
        h("button", { onclick: () => openPlan(id) }, "Open the draft plan"),
      ),
    );
    // Their most dangerous champion is the face of the match.
    api(`scout/${encodeURIComponent(prep.opponent)}`)
      .then(({ scout }) => {
        const [target] = scout.targets;
        if (target) card.prepend(art(target.champion, "red", { class: "art lit" }));
        card.querySelector(".when").after(h("p", { class: "soft" }, `${percent(scout.record.won / scout.record.games)} won of their last ${scout.record.games} games${target ? `. ${target.player} on ${target.champion}: ${target.won} of ${target.games} won` : ""}`));
      })
      .catch(() => {});
    return card;
  }

  const welcome = () =>
    h(
      "section",
      { class: "next-match" },
      h("h1", { class: "big" }, "Who do you play next?"),
      h("p", { class: "soft" }, "Name a professional team and you get their habits, champion pools, weak lanes and jungle paths. Any other team works too, for your own notes, drafts and plays."),
      newPrepForm(state, (id) => (location.hash = `#/prep/${id}`)),
    );

  function teamCard(squad) {
    if (!squad)
      return h("a", { class: "tile team-card", href: "#/team" }, h("h2", {}, "Set up your team"), h("p", { class: "soft" }, "Add your players and the champions they can play. The app then warns you when an opponent has the answer to them, and marks them in the draft room."), h("span", { class: "button" }, "Add your team"));
    return h(
      "a",
      { class: "tile team-card", href: "#/team" },
      h("h2", {}, squad.name),
      h("ul", {}, ROLES.map((role) => h("li", {}, roleIcon(role), h("strong", {}, squad.players[role] || "Open"), h("span", { class: "lineup" }, (squad.pools[role] ?? []).slice(0, 4).map((champion) => championIcon(champion)))))),
    );
  }

  function opponentCard(id, prep) {
    return h("a", { class: "tile opponent", href: `#/prep/${id}` }, h("strong", {}, prep.opponent), h("small", {}, `${whenText(prep.day)}, ${prep.done.length} of ${STEPS.length} steps`));
  }

  api("tiers/pro")
    .then(({ tiers }) => {
      const strongest = ROLES.map((role) => tiers.filter((entry) => entry.role === role).slice(0, 3));
      meta.replaceChildren(
        h("h2", {}, "What pro teams fight over"),
        h("div", { class: "meta" }, strongest.flatMap((entries, i) => entries.map((entry) => h("a", { href: `#/champion/${ROLES[i]}/${encodeURIComponent(entry.names[0])}`, title: `${entry.names[0]}: picked or banned in ${percent(entry.presence)} of games` }, championIcon(entry.names[0]), h("b", {}, percent(entry.presence)))))),
      );
    })
    .catch(() => {});
}
