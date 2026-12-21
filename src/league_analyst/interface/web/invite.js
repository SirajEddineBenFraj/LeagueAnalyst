// Opens an online room for this series, and makes the links for the other team and for spectators.

import { choices, h, send, toast } from "./core.js";
import { reveal } from "./fx.js";

export function inviteBox(series, number) {
  let seat = 0, seconds = 30, where = "lan";
  const box = h("dialog", { class: "panel-box", "aria-label": "Draft against someone", onclose: () => box.remove() });
  const start = h("button", { class: "primary" }, "Open the room");
  const form = h(
    "form",
    { onsubmit: (event) => { event.preventDefault(); open(); } },
    h("h1", {}, "Draft against someone"),
    h("p", { class: "soft" }, `Continues “${series.name}” from game ${number + 1}. Your notes, win chances and plans stay on your computer.`),
    h("div", { class: "field" }, "You draft for", choices("Your team", series.teams.map((team, i) => [i, team.name]), seat, (picked) => (seat = picked))),
    h("div", { class: "field" }, "Seconds for each turn", choices("Seconds", [[30, "30"], [60, "60"], [90, "90"]], seconds, (picked) => (seconds = picked))),
    h("div", { class: "field" }, "The other team is", choices("Where", [["lan", "On my network"], ["internet", "Somewhere else"], ["here", "Next to me"]], where, (picked) => (where = picked))),
    h("div", { class: "bar-row" }, start, h("button", { type: "button", onclick: () => box.close() }, "Cancel")),
  );
  box.append(form);
  document.body.append(box);
  box.showModal();
  reveal(box, { duration: 220 });

  async function open() {
    start.disabled = true;
    try {
      const games = structuredClone(series.games.slice(0, number + 1));
      const plain = { name: series.name, teams: series.teams, best_of: series.best_of, fearless: series.fearless, games };
      const { room, keys } = await send("rooms", { series: plain, seconds });
      const address = where === "here" ? location.origin + "/room.html" : (await send("rooms/share", { to: where })).address + "/";
      const mine = `/room.html#${room}/${keys[seat]}`;
      const link = (label, value) => {
        const field = h("input", { value, readonly: true, "aria-label": label, style: "flex:1", onfocus: () => field.select() });
        const copy = h("button", { type: "button", onclick: async () => { await navigator.clipboard.writeText(value); copy.textContent = "Copied"; } }, "Copy");
        return h("div", { class: "field" }, label, h("div", { class: "bar-row", style: "flex-wrap:nowrap" }, field, copy));
      };
      form.replaceChildren(
        h("h1", {}, "The room is open"),
        link(`For ${series.teams[1 - seat].name}`, `${address}#${room}/${keys[1 - seat]}`),
        link("For spectators, who can only watch", `${address}#${room}`),
        where === "lan" && h("p", { class: "soft" }, "Windows may ask whether Python can use your network. Guests only reach this room, and nothing else in the app."),
        h("div", { class: "bar-row" }, h("a", { class: "button primary", href: mine, target: "_blank" }, "Take your seat"), h("button", { type: "button", onclick: () => box.close() }, "Done")),
      );
    } catch (error) {
      start.disabled = false;
      toast(error.message);
    }
  }
}
