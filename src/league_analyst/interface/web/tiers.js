// Tier lists: ranked and professional champions, duos, and items.

import { api, art, championField, championIcon, choices, h, itemIcon, loading, percent, ROLES, roleIcon, store, title } from "./core.js";
import { settle } from "./fx.js";
import { gainsView } from "./gains.js";
import { makerView } from "./maker.js";
import { loadItems } from "./plan.js";

const OWN = "own";
const KINDS = {
  ranked: ["Ranked", "Every rank on the current patch, from OP.GG. The arrow shows how far a champion moved since yesterday."],
  pro: ["Pro play", "The last 90 days. The order is how often teams pick or ban a champion, because they fight over what is strong."],
  duos: ["Duos", "Pairs in the last 90 days of pro play, by win rate. Few games count for less, so a lucky week doesn't reach the top."],
  gains: ["Item gains", "How much more often a champion wins with each item, next to others bought at the same moment. From ranked games on the current patch."],
  items: ["Items", "Finished items in the last 200 pro games. Late items look better than they are, because teams that are ahead reach them more."],
};

export function tiersPage(page, state) {
  let { kind, role, champion } = store.get("tiers", { kind: "ranked", role: "jungle" });
  const about = h("p");
  const body = h("div", { class: "stack" });
  const loaded = {};
  let visit = 0;

  async function show() {
    store.set("tiers", { kind, role, champion });
    const mine = ++visit;
    heading.textContent = kind === OWN ? "Your tier lists" : "What wins now";
    about.textContent = kind === OWN ? "Rank champions, items or duos the way you see them. Everything saves by itself." : KINDS[kind][1];
    roles.hidden = kind === OWN;
    if (kind === OWN) return body.replaceChildren(makerView(state));
    if (kind === "gains") return showGains();
    if (!loaded[kind]) body.replaceChildren(loading(kind === "items" ? "Reading 200 pro games. The first time takes up to a minute" : "Getting the list"));
    try {
      const [answer, items] = await Promise.all([(loaded[kind] ??= api(`tiers/${kind}`)), kind === "items" ? loadItems() : {}]);
      if (mine !== visit) return;
      const numbers = Object.fromEntries(Object.entries(items).map(([id, item]) => [item.name, id]));
      const shown = answer.tiers.filter((entry) => entry.role === role || entry.partnerRole === role);
      body.replaceChildren(
        ...["S", "A", "B", "C", "D"].flatMap((tier) => {
          const entries = shown.filter((entry) => entry.tier === tier);
          return entries.length ? [h("section", { class: `tier${kind === "duos" || kind === "items" ? " long" : ""}`, "aria-label": `Tier ${tier}` }, h("b", { class: "grain" }, tier), h("div", {}, entries.map((entry) => line(entry, numbers))))] : [];
        }),
      );
      if (!shown.length) body.replaceChildren(h("p", { class: "soft" }, "Nothing with enough games in this role."));
      settle(body.querySelectorAll(".tier > b, .ranked"), 7);
    } catch (error) {
      delete loaded[kind];
      if (mine === visit) body.replaceChildren(h("p", { class: "hint" }, error.message), h("button", { onclick: show }, "Try again"));
    }
  }

  function showGains() {
    const inRole = state.champions.filter((c) => c.roles.slice(0, 2).includes(role));
    if (!inRole.some((c) => c.name === champion)) champion = [...inRole].sort((a, b) => b.games - a.games)[0].name;
    body.replaceChildren(
      h("div", { class: "bar-row" }, championIcon(champion, { width: 48 }), championField("Champion", inRole, champion, (name) => { champion = name; show(); }), h("a", { class: "button", href: `#/champion/${role}/${encodeURIComponent(champion)}` }, `Full build for ${champion}`)),
      gainsView(champion, role),
    );
  }

  function line(entry, numbers) {
    const { names, games, winRate, presence, moved, partnerRole } = entry;
    const amount = `${games >= 10000 ? `${Math.round(games / 1000)}k` : games.toLocaleString("en")} games`;
    const note = kind === "pro" ? `${percent(presence)} picked or banned` : moved ? `${amount} ${moved > 0 ? "▲" : "▼"}${Math.abs(moved)}` : amount;
    const inside = [
      ...(kind === "items" ? [h("img", { src: itemIcon(numbers[names[0]]), alt: "", loading: "lazy" })] : names.map((name) => championIcon(name))),
      h("span", {}, h("strong", {}, names.join(" + ")), h("small", {}, note)),
      h("b", { title: "Win rate" }, percent(winRate)),
    ];
    if (kind === "items") return h("div", { class: "ranked" }, inside);
    const [champion] = names;
    const address = `#/champion/${(partnerRole === role ? partnerRole : entry.role)}/${encodeURIComponent(partnerRole === role ? names[1] : champion)}`;
    const node = h("a", { class: "ranked", href: address, title: `${names.join(" and ")}: ${percent(winRate, 1)} of ${games.toLocaleString("en")} games won` }, inside);
    // Pictures are large, so they load when somebody points at them.
    node.onpointerenter = () => {
      if (!node.querySelector(".art")) node.prepend(art(champion, "plain", { class: "art lit" }));
    };
    return node;
  }

  const heading = h("h1", { class: "big" });
  const roles = h("div", { class: "bar-row" }, choices("Role", ROLES.map((r) => [r, roleIcon(r)]), role, (next) => { role = next; show(); }), h("span", { class: "soft" }, `Patch ${title(state.patch ?? "")}`));
  page.replaceChildren(
    h(
      "div",
      { class: "page" },
      h("header", {}, heading, about),
      h("div", { class: "bar-row" }, choices("List", [...Object.entries(KINDS).map(([key, [label]]) => [key, label]), [OWN, "Make your own"]], kind, (next) => { kind = next; show(); }), roles),
      body,
    ),
  );
  show();
}
