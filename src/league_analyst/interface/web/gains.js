// How much each item raises the win rate, one purchase at a time.

import { h, loading, percent, points, send } from "./core.js";
import { settle } from "./fx.js";
import { item, loadItems } from "./plan.js";

const ORDER = ["First item", "Second item", "Third item", "Fourth item"];
const SHOWN = 8;

/** Choosing an item in one step shows what works after it in the next. */
export function gainsView(champion, role, against) {
  const steps = h("div", { class: "gain-steps" });
  const lead = h("p", { class: "soft" });
  const node = h("section", { class: "tile gains" }, h("h2", {}, "How much each item adds"), lead, steps, h("p", { class: "small" }));
  const path = [];
  let found = null, names = {};

  /** What was bought after exactly this path, or anything at this point when too few did that. */
  function stepAt(index) {
    const chain = found.chains.find((step) => step.number === index + 1);
    const after = index && path.length >= index ? chain?.items.filter((gain) => path.slice(0, index).every((id, i) => gain.path[i] === id)) : null;
    if (after?.length) return { step: chain, gains: after, exact: true };
    const single = found.singles.find((step) => step.number === index + 1);
    return single && { step: single, gains: single.items.filter((gain) => !path.slice(0, index).includes(gain.path[0])), exact: index === 0 };
  }

  /** The clearest gains, and the most common choices, which matter even when they gain little. */
  function chooseFrom(gains) {
    const best = [...gains].sort((a, b) => b.is_clear - a.is_clear || b.gain - a.gain);
    const common = [...gains].sort((a, b) => b.games - a.games).slice(0, 3);
    return [...new Set([...best.slice(0, SHOWN - 3), ...common])].sort((a, b) => b.gain - a.gain);
  }

  function draw() {
    const shown = ORDER.map((_, index) => stepAt(index)).filter(Boolean).map((found) => ({ ...found, list: chooseFrom(found.gains) }));
    const widest = Math.max(0.02, ...shown.flatMap(({ list }) => list.map((gain) => Math.min(0.08, Math.abs(gain.gain)))));
    steps.replaceChildren(
      ...shown.map(({ step, list, exact }, index) => {
        return h(
          "div",
          { class: "gain-step" },
          h("header", {}, h("h3", {}, ORDER[index]), h("b", { class: "grain" }, percent(step.win_rate, 1)), h("small", {}, `average, ${step.games.toLocaleString("en")} games`)),
          index > 0 && h("small", { class: "after" }, exact ? h("span", { class: "items" }, "after ", path.slice(0, index).map(item)) : path.length >= index ? "Too few games after exactly that, so after anything" : "after anything"),
          h("div", {}, list.map((gain) => line(gain, index, widest))),
        );
      }),
    );
  }

  function line(gain, index, widest) {
    const id = gain.path.at(-1);
    const good = gain.gain >= 0;
    const size = (value) => (Math.min(widest, Math.abs(value)) / widest) * 50;
    return h(
      "button",
      {
        class: `gain${gain.is_clear ? "" : " unsure"}`, "aria-pressed": String(path[index] === id),
        title: `${names[id]?.name}: ${percent(gain.win_rate, 1)} of ${gain.games.toLocaleString("en")} games won. Luck alone explains up to ${points(gain.error).slice(1)} points.`,
        onclick: () => {
          if (path[index] === id) path.length = index;
          else if (path.length >= index) path.splice(index, path.length, id);
          else return;
          draw();
        },
      },
      item(id),
      h("span", { class: "gain-name" }, h("strong", {}, names[id]?.name ?? "Item"), h("small", {}, `${gain.games.toLocaleString("en")} games`)),
      h("i", { "aria-hidden": "true" }, h("em", { class: good ? "good" : "bad", style: `width:${size(gain.gain)}%;${good ? "left" : "right"}:50%` })),
      h("b", { class: gain.is_clear ? (good ? "up" : "down") : "soft" }, points(gain.gain)),
    );
  }

  (async () => {
    steps.replaceChildren(loading("Adding up this champion's most common matchups"));
    try {
      [found, names] = await Promise.all([send("items/gains", { champion, role, against: against ?? null }, { late: true }), loadItems()]);
      if (!found.singles.length) return void steps.replaceChildren(h("p", { class: "soft" }, "There are too few games to compare items."));
      lead.textContent = `Points of win rate, compared with everyone who bought an item at the same moment${against ? ` against ${against}` : `, over the ${found.opponents.length} most common matchups`}. Press an item to see what works after it.`;
      node.lastChild.textContent = "Games that reach a later item are won more often whatever it is, so each step has its own average. Faded items could be luck. Items that players mostly buy when they are already ahead, like Guardian Angel, still look a little better than they are.";
      draw();
      settle(steps.querySelectorAll(".gain"));
    } catch (error) {
      steps.replaceChildren(h("p", { class: "soft" }, error.message));
    }
  })();
  return node;
}
