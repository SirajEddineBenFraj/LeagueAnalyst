// Items, skill points and runes, and the short plan for one champion against its lane opponent.

import { art, h, itemIcon, loading, runeList, send, title } from "./core.js";
import { arrive } from "./draftfx.js";

const STYLES = { aggressive: "Play it aggressively", defensive: "Play it safe" };
const SPELLS = { 1: "Cleanse", 3: "Exhaust", 4: "Flash", 6: "Ghost", 7: "Heal", 11: "Smite", 12: "Teleport", 14: "Ignite", 21: "Barrier" };
const LEVELS_SHOWN = 9;
let catalog = {};

export async function loadItems() {
  if (!Object.keys(catalog).length) catalog = (await (await fetch("/api/items")).json()).items ?? {};
  return catalog;
}

export function item(id) {
  const known = catalog[id];
  const name = known?.name ?? "Item";
  return h("span", { class: "item", title: known ? `${name}, ${known.cost.toLocaleString("en")} gold` : name }, h("img", { src: itemIcon(id), alt: name }));
}

/** Items in a row. With `ordered`, arrows say that the order matters. */
export const items = (ids, ordered) =>
  h("span", { class: "items" }, ids.flatMap((id, index) => (ordered && index ? [h("span", { class: "then", "aria-hidden": "true" }, "›"), item(id)] : [item(id)])));

export const skills = (order, levels = order.length) =>
  h("span", { class: "skills", role: "img", "aria-label": `Points: ${order.slice(0, levels).join(", ")}` }, order.slice(0, levels).map((key) => h("i", { "data-key": key }, key)));

export const spells = (ids) => ids.map((id) => SPELLS[id] ?? "Spell").join(" and ");

export function runes(page) {
  const node = h("span", { class: "runes" });
  if (page)
    runeList().then((known) =>
      node.replaceChildren(
        ...[...page.runes, page.secondary, ...page.secondary_runes].filter((id) => known[id]).map((id) => h("img", { src: known[id].icon, alt: known[id].name, title: known[id].name })),
      ),
    );
  return node;
}

/** What OP.GG recommends for a lane. It says nothing for even ones. */
export const styleOf = ({ style }) => (STYLES[style] ? ` ${STYLES[style]}.` : "");

export const winRate = (choice) => (choice.games ? `${Math.round((choice.won / choice.games) * 100)}% won, ${choice.games.toLocaleString("en")} games` : "");

/** The matchup's own choices, or the usual ones where the matchup has too few games. */
export function best({ usual, matchup }, part) {
  const [special] = matchup?.[part] ?? [];
  return special && (special.games ?? 0) >= 30 ? special : usual[part][0];
}

export function buildPath(build) {
  const [start, core] = [best(build, "boots"), best(build, "cores")];
  return [...(core?.ids.slice(0, 1) ?? []), ...(start?.ids ?? []), ...(core?.ids.slice(1) ?? [])];
}

/** Opens in the row across, because that is who this plan is against. */
export function planRow({ side, champion, role, against, enemies, onClose }) {
  const body = h("div", { class: "plan-steps" }, loading("Asking for the best builds"));
  const lead = h("div", { class: "plan-lead" }, h("h2", {}, champion), h("p", {}, against ? `into ${against}` : `${title(role)}, no opponent yet`));
  const address = [role, champion, against].filter(Boolean).map(encodeURIComponent).join("/");
  const node = h(
    "section",
    { class: `plan ${side}`, "aria-label": `Plan for ${champion}` },
    art(champion, side, { class: "art lit" }),
    lead,
    body,
    h(
      "div",
      { class: "plan-links" },
      h("button", { onclick: onClose }, "Close"),
      against && h("a", { class: "button primary", href: `#/matchup/${address}` }, "Watch the matchup"),
      h("a", { class: "button", href: `#/champion/${address}` }, "Full build and resets"),
    ),
  );
  fill().catch((error) => body.replaceChildren(h("p", {}, error.message)));
  return node;

  async function fill() {
    const [build] = await Promise.all([send("builds", { champion, role, against, enemies }), loadItems()]);
    const { matchup, usual, changes } = build;
    if (matchup?.lane_winner) lead.append(h("p", {}, `${matchup.lane_winner} usually wins this lane.${styleOf(matchup)}`));
    if (matchup?.tip) lead.append(h("p", {}, matchup.tip));
    const step = (label, content) => content && h("div", {}, h("small", {}, label), content);
    const order = (matchup?.skills.length ? matchup : usual).skills;
    body.replaceChildren(
      ...[
        step("Start", best(build, "starters") && items(best(build, "starters").ids)),
        step("Build, in order", items(buildPath(build), true)),
        step(`Points: ${(matchup?.priority.length ? matchup : usual).priority.join(", then ")}`, skills(order, LEVELS_SHOWN)),
        step("Runes", runes(best(build, "runes"))),
        ...changes.slice(0, 2).map((change) => step(change.why, item(change.item))),
      ].filter(Boolean),
    );
    arrive(body);
  }
}
