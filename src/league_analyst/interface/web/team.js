// Your own team: who plays, and what each of them is ready to play on stage.

import { api, ask, championIcon, h, ROLES, roleIcon, title, toast } from "./core.js";
import { championEntry, pickBox } from "./pick.js";
import { loadPreps, saveSquad } from "./preps.js";

const FROM_PRO = 8;

export function teamPage(page, state) {
  loadPreps().then(({ squad }) => {
    const mine = squad ?? { name: "", players: {}, pools: {} };
    let saving;
    const rows = h("div", { class: "stack", style: "gap:6px" });

    function save() {
      clearTimeout(saving);
      saving = setTimeout(() => saveSquad({ ...mine, name: mine.name || "My team" }).catch((error) => toast(error.message)), 350);
    }

    function draw() {
      rows.replaceChildren(
        ...ROLES.map((role) => {
          const pool = (mine.pools[role] ??= []);
          const free = state.champions.filter((c) => !pool.includes(c.name));
          const usual = (c) => c.roles.slice(0, 2).includes(role);
          return h(
            "section",
            { class: "tile squad-row" },
            roleIcon(role),
            h("input", { value: mine.players[role] ?? "", placeholder: `${title(role)} player`, "aria-label": `${title(role)} player`, maxlength: 40, onchange: (event) => { mine.players[role] = event.target.value.trim(); save(); } }),
            h(
              "div",
              { class: "pool" },
              pool.map((champion, i) =>
                h(
                  "span",
                  {},
                  h("button", { title: i ? `Make ${champion} the first choice` : `${champion}, the first choice`, "aria-label": i ? `Make ${champion} the first choice` : `${champion}, the first choice`, onclick: () => { pool.unshift(...pool.splice(i, 1)); draw(); save(); } }, championIcon(champion, { title: null })),
                  h("button", { class: "remove", "aria-label": `Remove ${champion}`, onclick: () => { pool.splice(i, 1); draw(); save(); } }, "×"),
                ),
              ),
              h("button", { class: "add", title: "Add champions", "aria-label": `Add champions for ${role}`, onclick: () => pickBox(`Champions for ${mine.players[role] || role}`, [{ heading: title(role), entries: free.filter(usual).map(championEntry) }, { heading: "Everyone else", entries: free.filter((c) => !usual(c)).map(championEntry) }], (name) => { if (!pool.includes(name)) pool.push(name); draw(); save(); return true; }) }, "+"),
            ),
          );
        }),
      );
    }

    const name = h("input", { class: "plan-name", list: "pro-teams", value: mine.name, placeholder: "Your team's name", "aria-label": "Your team's name", maxlength: 60, onchange: () => { mine.name = name.value.trim(); save(); } });
    const fill = h("button", { onclick: async () => {
      if (Object.values(mine.pools).some((pool) => pool.length) && !(await ask("Replace your players and their champions?", { detail: `They come from the latest games of ${name.value.trim() || "this team"}.`, yes: "Replace them" }))) return;
      try {
        const { scout } = await api(`scout/${encodeURIComponent(name.value.trim())}`);
        mine.name = scout.team;
        for (const player of scout.players) [mine.players[player.role], mine.pools[player.role]] = [player.name, player.pool.slice(0, FROM_PRO).map((pick) => pick.champion)];
        name.value = mine.name;
        draw();
        save();
      } catch {
        toast("The pro library doesn't have this team, so fill it in by hand");
      }
    } }, "Fill from pro games");

    page.replaceChildren(
      h(
        "div",
        { class: "page" },
        h("header", {}, h("h1", { class: "big" }, "My team"), h("p", {}, "Add what each player is ready to play, the best first. The draft room marks these, and every prep warns you where the opponent has the answer.")),
        h("div", { class: "bar-row" }, name, h("datalist", { id: "pro-teams" }, state.teams.map((team) => h("option", { value: team.name }))), fill),
        rows,
        h("p", { class: "small" }, "Press a champion to make it the first choice. Everything saves by itself."),
      ),
    );
    draw();
  });
}
