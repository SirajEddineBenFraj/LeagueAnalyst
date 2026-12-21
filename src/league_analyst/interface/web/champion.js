// One champion: how the best players build it, what changes against an opponent, and what to buy now.

import { api, art, championField, championIcon, choices, h, loading, percent, ROLES, roleIcon, send, store } from "./core.js";
import { count, reveal, settle } from "./fx.js";
import { gainsView } from "./gains.js";
import { best, buildPath, item, items, loadItems, runes, skills, spells, styleOf, winRate } from "./plan.js";

export function championPage(page, state, [role, me, them]) {
  const last = store.get("champion", ["jungle", "Lee Sin", null]);
  if (!me) [role, me, them] = last;
  const champion = state.champions.find((c) => c.name === me) ?? state.champions[0];
  me = champion.name;
  role = ROLES.includes(role) ? role : (champion.roles[0] ?? "mid");
  store.set("champion", [role, me, them ?? null]);
  const go = (nextRole, nextMe, nextThem) => (location.hash = `#/champion/${[nextRole, nextMe, nextThem].filter(Boolean).map(encodeURIComponent).join("/")}`);
  const figures = h("div", { class: "bar-row", style: "gap:34px" });
  const body = h("div", {}, loading("Asking for the best builds"));

  page.replaceChildren(
    h(
      "div",
      { class: "page" },
      h("div", { class: "bar-row" }, choices("Role", ROLES.map((r) => [r, roleIcon(r)]), role, (next) => go(next, me, null)), championField("Champion", state.champions, me, (name) => go(state.champions.find((c) => c.name === name).roles[0] ?? role, name, null))),
      h("header", { class: "hero" }, art(me, "plain", { class: "art lit" }), h("h1", {}, me), figures),
      body,
    ),
  );
  reveal(page.querySelector(".hero"), { duration: 340 });
  load().catch((error) => body.replaceChildren(h("p", { class: "hint" }, error.message)));

  async function load() {
    const [build] = await Promise.all([send("builds", { champion: me, role, against: them ?? null }), loadItems()]);
    const { usual, matchup, changes } = build;
    const now = matchup ?? usual;
    const figure = (value, label) => h("div", { class: "figure" }, h("b", { class: "grain" }, value), h("span", { class: "soft" }, label));
    figures.replaceChildren(
      figure(percent(now.win_rate), matchup ? `won against ${them}` : "of games won"),
      figure(now.games.toLocaleString("en"), matchup ? "games of this matchup, all ranks" : "games, Master and above"),
    );
    const step = (label, content, note) => h("div", { class: "tile" }, h("small", {}, label), content, note && h("p", {}, note));
    const starter = best(build, "starters"), core = best(build, "cores"), boots = best(build, "boots"), page_ = best(build, "runes");
    const order = (matchup?.skills.length ? matchup : usual).skills;
    const priority = (matchup?.priority.length ? matchup : usual).priority;
    const spell = best(build, "spells");
    const taken = new Set([...(core?.ids ?? []), ...(boots?.ids ?? [])]);
    const later = usual.slots.flatMap((slot) => {
      const next = slot.find((choice) => !taken.has(choice.ids[0]));
      return next ? [taken.add(next.ids[0]) && next.ids[0]] : [];
    });
    const steps = h(
      "div",
      { class: "steps-grid" },
      [
        starter && step("Start with", items(starter.ids), winRate(starter)),
        page_ && step("Runes", runes(page_), winRate(page_)),
        spell && step("Spells", h("strong", {}, spells(spell.ids)), winRate(spell)),
        core && step("First three items", items(core.ids, true), winRate(core)),
        boots && step("Boots", items(boots.ids), winRate(boots)),
        later.length > 0 && step("After that", items(later, true), "The most common items after these."),
      ].filter(Boolean),
    );
    body.replaceChildren(
      h(
        "div",
        { class: "split" },
        h(
          "div",
          { class: "stack" },
          h("div", { class: "bar-row" }, h("h2", {}, them ? "Your plan into" : "Plan for an opponent"), championField("Pick an opponent", state.champions.filter((c) => c.roles.includes(role) && c.name !== me), them, (name) => name !== me && go(role, me, name)), them && h("button", { onclick: () => go(role, me, null) }, "Any opponent"), them && h("a", { class: "button", href: `#/matchup/${[role, me, them].map(encodeURIComponent).join("/")}` }, "Watch this matchup")),
          matchup?.lane_winner && h("p", { style: "font-size:17px" }, `${matchup.lane_winner} usually wins the lane${matchup.solo_kill_winner ? `, and ${matchup.solo_kill_winner} gets more solo kills` : ""}.${styleOf(matchup)}${matchup.tip ? ` ${matchup.tip}` : ""}`),
          them && !matchup && h("p", { class: "hint" }, "There are too few ranked games of this matchup for its own build, so this is the usual one."),
          changes.length > 0 && h("div", {}, h("h2", { style: "margin-bottom:8px" }, "Change this against them"), h("ul", { class: "changes" }, changes.map((change) => h("li", {}, item(change.item), change.why)))),
          steps,
          h("section", { class: "tile" }, h("h2", {}, `Points: ${priority.join(", then ")}`), h("p", { class: "soft", style: "margin:4px 0 12px" }, "Which ability gets a point at each level."), skills(order)),
          gainsView(me, role, them),
          !them && opponents(usual),
          proBuilds(),
        ),
        buyBox(buildPath(build)),
      ),
    );
    settle(steps.children);
    if (changes.length) settle(body.querySelectorAll(".changes li"));
  }

  function opponents({ good_against: good, bad_against: bad }) {
    const list = (heading, champions) =>
      h("div", {}, h("h3", { style: "margin-bottom:6px" }, heading), champions.slice(0, 5).map((o) => h("a", { href: `#/champion/${[role, me, o.champion].map(encodeURIComponent).join("/")}`, title: `${o.games} games` }, championIcon(o.champion), o.champion, h("b", { class: o.win_rate >= 0.5 ? "up" : "down" }, percent(o.win_rate)))));
    return h("section", { class: "tile" }, h("div", { class: "opponents" }, list("Hardest opponents", bad), list("Easiest opponents", good)));
  }

  function proBuilds() {
    const list = h("ol", { class: "pro-builds" }, h("li", {}, h("span"), loading("Asking what pros built lately")));
    api(`builds/pro/${encodeURIComponent(me)}`)
      .then(({ builds }) => {
        const shown = builds.filter((build) => build.role === role).slice(0, 8);
        list.replaceChildren(
          ...(shown.length
            ? shown.map((build) => h("li", { class: build.won ? "won" : "" }, h("span", {}, h("strong", {}, build.player), h("small", { style: "display:block" }, `${build.team} against ${build.against}, ${build.playedAt}, ${build.won ? "won" : "lost"}, ${build.keystone}`)), items(build.items)))
            : [h("p", { class: "soft" }, "No recent pro game in this role.")]),
        );
      })
      .catch((error) => list.replaceChildren(h("p", { class: "soft" }, error.message)));
    return h("section", { class: "tile" }, h("h2", { style: "margin-bottom:10px" }, "What pros built lately"), list);
  }

  /** What to do with the gold you are holding, counting what is already in the bag. */
  function buyBox(targets) {
    const owned = [];
    let gold = 1300, request = 0;
    const number = h("output", { class: "grain" }, "1,300");
    const buys = h("div", { class: "items" });
    const text = h("p", { style: "font-size:18px;font-weight:700;line-height:1.3" });
    const waits = h("ol", { class: "thresholds" });
    const bag = h("div", { class: "items" });
    const bought = h("button", { onclick: take }, "Bought it");
    let plan = null;

    async function draw() {
      const mine = ++request;
      const answer = await send("purchase", { targets, owned, gold });
      if (mine !== request) return;
      plan = answer;
      const known = await loadItems();
      const name = (id) => known[id]?.name ?? "this item";
      buys.replaceChildren(...plan.buys.map(item));
      const finished = plan.buys.filter((id) => targets.includes(id));
      text.textContent = plan.buys.length
        ? `${finished.length ? `Finish ${finished.map(name).join(" and ")}` : `Buy ${plan.buys.map(name).join(", ")}`}${plan.left ? `. ${plan.left} gold left` : ""}.`
        : plan.towards
          ? "Nothing useful yet. Stay for another wave if it is safe."
          : "Your build is complete.";
      waits.replaceChildren(
        ...(plan.thresholds.length
          ? [h("li", { style: "display:block" }, h("strong", {}, `Worth waiting for on the way to ${name(plan.towards)}`)), ...plan.thresholds.map((step) => h("li", { class: step.gold > gold ? "no" : "" }, item(step.item), name(step.item), h("b", {}, step.gold.toLocaleString("en"))))]
          : []),
      );
      bag.replaceChildren(...(owned.length ? owned.map(item) : [h("span", { class: "soft" }, "Empty")]));
      bought.disabled = !plan.buys.length;
    }

    async function take() {
      const known = await loadItems();
      const parts = (id) => (known[id]?.parts ?? []).flatMap((part) => [part, ...parts(part)]);
      for (const id of plan.buys) {
        for (const part of parts(id)) {
          const at = owned.indexOf(part);
          if (at >= 0) owned.splice(at, 1);
        }
        owned.push(id);
      }
      set(plan.left);
    }
    function set(value) {
      gold = value;
      slider.value = value;
      count(number, value, (shown) => Math.round(shown).toLocaleString("en"));
      draw();
    }
    const slider = h("input", { type: "range", min: 0, max: 4500, step: 25, value: gold, "aria-label": "Gold on this reset", oninput: () => { number.shown = undefined; set(Number(slider.value)); } });
    draw();
    return h(
      "aside",
      { class: "tile buy" },
      h("h2", {}, "What do I buy now?"),
      number,
      h("span", { class: "soft" }, "gold on this reset"),
      slider,
      buys,
      text,
      h("div", { class: "bar-row", style: "margin-top:14px" }, bought, h("button", { onclick: () => { owned.length = 0; draw(); } }, "Empty the bag")),
      h("div", { style: "margin-top:14px" }, h("small", { class: "soft" }, "In your bag"), bag),
      waits,
    );
  }
}
