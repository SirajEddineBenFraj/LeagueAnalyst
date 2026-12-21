// A box to choose champions or items from, with a search. Used wherever something has to be filled in.

import { championIcon, h, itemIcon, named } from "./core.js";

/**
 * `groups` are lists of { value, name, note, icon } under a heading. `onPick` gets the value, and
 * keeps the box open by returning true. Gives back a function that shows changes to the groups.
 */
export function pickBox(heading, groups, onPick) {
  const list = h("div", { class: "pick-groups" });
  const field = h("input", {
    type: "search", placeholder: "Search", "aria-label": `Search ${heading.toLowerCase()}`, oninput: draw,
    onkeydown: (event) => {
      if (event.key !== "Enter") return;
      event.preventDefault();
      list.querySelector("button")?.click();
    },
  });
  const box = h(
    "dialog",
    { class: "pick-box", "aria-label": heading, onclose: () => box.remove(), onclick: (event) => event.target === box && box.close() },
    h("header", {}, h("h2", {}, heading), field, h("button", { onclick: () => box.close() }, "Done")),
    list,
  );

  function choose(button, value) {
    if (!onPick(value)) return box.close();
    button.setAttribute("aria-pressed", "true");
    field.select();
  }

  function draw() {
    const shown = groups
      .map((group) => ({ ...group, entries: named(field.value, group.entries) }))
      .filter((group) => group.entries.length);
    list.replaceChildren(
      ...(shown.length
        ? shown.map((group) =>
            h(
              "section",
              {},
              h("h3", {}, group.heading),
              h("div", {}, group.entries.map((entry) => h("button", { title: entry.note ? `${entry.name}, ${entry.note}` : entry.name, "aria-label": entry.name, onclick: (event) => choose(event.currentTarget, entry.value) }, entry.icon()))),
            ),
          )
        : [h("p", { class: "soft" }, "Nothing with this name.")]),
    );
  }

  draw();
  document.body.append(box);
  box.showModal();
  field.focus();
  return draw;
}

export const championEntry = (champion) => ({ value: champion.name, name: champion.name, icon: () => championIcon(champion.name) });
export const itemEntry = (id, item) => ({
  value: Number(id), name: item.name, note: `${item.cost.toLocaleString("en")} gold`, icon: () => h("img", { src: itemIcon(id), alt: "", loading: "lazy" }),
});
