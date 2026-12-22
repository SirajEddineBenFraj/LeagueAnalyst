// Everything about one opponent on one page: how to beat them, whom to ban, what to watch, and your own notes.

import { api, art, ask, championIcon, choices, h, loading, percent, points, poll, ROLES, roleIcon, send, title, toast } from "./core.js";
import { clearView } from "./clear.js";
import { exchange, move, settle, spring } from "./fx.js";
import { championEntry, pickBox } from "./pick.js";
import { deletePrep, inOrder, loadPreps, newPrep, newPrepForm, openPlan, opponentCard, REGIONS, savePrep, scoutPlayers, setActive, STEPS, whenText } from "./preps.js";
import { proGame } from "./pro.js";

const TONES = [["weakness", "How to beat them"], ["strength", "Be careful"], ["habit", "Habits"]];
const POOL_SHOWN = 6;

/** The prep for this team, made now if there is none. */
async function prepFor(opponent) {
  const { preps } = await loadPreps();
  const [known] = Object.entries(preps).find(([, prep]) => prep.opponent === opponent) ?? [];
  const id = known ?? `prep-${Date.now().toString(36)}`;
  if (!known) await savePrep(id, newPrep(opponent));
  location.replace(`#/prep/${id}`);
}

export function prepPage(page, state, [id, opponent]) {
  let gone = false;
  if (id === "new" && opponent) return void prepFor(opponent);
  loadPreps().then(({ preps, squad }) => {
    if (gone) return;
    if (!id || !preps[id]) return list(preps);
    setActive(id);
    hub(preps, squad);
  });
  return () => (gone = true);

  function list(preps) {
    const cards = inOrder(preps).map(([key, prep]) => opponentCard(key, prep));
    page.replaceChildren(
      h("div", { class: "page" }, h("header", {}, h("h1", { class: "big" }, "Opponents"), h("p", {}, "One page for each team you play: habits, bans, drafts, plays and notes.")), newPrepForm(state, (key) => (location.hash = `#/prep/${key}`)), cards.length ? h("div", { class: "opponent-list large dim" }, cards) : h("p", { class: "soft" }, "Nobody yet. Name your next opponent above.")),
    );
  }

  function hub(preps, squad) {
    const prep = () => preps[id];
    let saving;
    /** Saves a moment after the last change, so typing doesn't write a file for every letter. */
    function change(more) {
      preps[id] = { ...prep(), ...more };
      clearTimeout(saving);
      saving = setTimeout(() => savePrep(id, prep()).catch((error) => toast(error.message)), 350);
    }
    const others = inOrder(preps).filter(([key]) => key !== id);
    const steps = h("nav", { class: "prep-steps", "aria-label": "Steps" });
    const numbers = h("div", { class: "numbers" });
    const findings = h("div", { class: "findings" }, loading("Reading their latest games"));
    const players = h("div", { class: "scouted" });
    const habits = h("div", { class: "tile habits", hidden: true });
    const bans = h("div", { class: "stack" });
    const risks = h("div");
    const jungler = h("section", { class: "tile", hidden: true });
    const games = h("div", { class: "pro-list dim" });
    const plays = h("div", { class: "bar-row" });
    let scouted = null, head;

    /** The champion they are most dangerous on is the face of the page. */
    function face([target]) {
      if (!target || head.querySelector(".art")) return;
      head.classList.add("pictured");
      head.prepend(art(target.champion, "red", { class: "art lit", "data-fly": `art-${target.champion}` }));
    }

    function drawSteps() {
      steps.replaceChildren(
        ...STEPS.map(([step, name], i) => {
          const done = prep().done.includes(step);
          return h(
            "div",
            { class: done ? "done" : "" },
            h("button", { "aria-pressed": String(done), "aria-label": `${name}: ${done ? "done" : "not done"}`, title: done ? "Mark as not done" : "Mark as done", onclick: () => { change({ done: done ? prep().done.filter((s) => s !== step) : [...prep().done, step] }); drawSteps(); move(steps.children[i].firstChild, { scale: [0.7, 1] }, { duration: 340, easing: spring(0.3) }); } }, done ? "✓" : String(i + 1)),
            h("a", { href: `#/prep/${id}`, onclick: (event) => { event.preventDefault(); document.getElementById(`step-${step}`)?.scrollIntoView({ behavior: "smooth", block: "start" }); } }, name),
          );
        }),
      );
    }

    const toggleBan = (champion) => {
      const now = prep().bans;
      change({ bans: now.includes(champion) ? now.filter((c) => c !== champion) : [...now, champion] });
      drawBans();
      drawPlayers();
      if (!now.includes(champion)) move(bans.querySelector(`.ban-list [title="Remove ${CSS.escape(champion)}"]`), { scale: [1.7, 0.92, 1], rotate: ["-9deg", "2deg", "0deg"], opacity: [0, 1, 1] }, { duration: 300, easing: "ease-out" });
    };

    function drawBans() {
      const chosen = prep().bans;
      const target = (t) => h("button", { class: "target", "aria-pressed": String(chosen.includes(t.champion)), onclick: () => toggleBan(t.champion) }, championIcon(t.champion), h("span", {}, h("strong", {}, t.champion), h("small", {}, `${t.player}: ${t.won} of ${t.games} won, ${percent(t.share)} of games`)));
      bans.replaceChildren(
        h("div", { class: "bar-row ban-list" }, chosen.map((champion) => h("button", { title: `Remove ${champion}`, "aria-label": `Remove ${champion}`, onclick: () => toggleBan(champion) }, championIcon(champion))), h("button", { onclick: () => pickBox("Add a ban", [{ heading: "Champions", entries: state.champions.map(championEntry) }], (name) => { if (!prep().bans.includes(name)) toggleBan(name); }) }, "Add a ban"), !chosen.length && h("span", { class: "soft" }, "Your ban list is empty. Press the champions you want to take away.")),
        ...(scouted?.targets.length ? [h("div", { class: "targets dim" }, scouted.targets.map(target))] : []),
      );
    }

    function drawPlayers() {
      if (!scouted) return;
      const chosen = new Set(prep().bans);
      players.replaceChildren(
        ...ROLES.map((role) => scouted.players.find((p) => p.role === role)).filter(Boolean).map((player) =>
          h(
            "section",
            { class: "tile" },
            h("header", {}, roleIcon(player.role), h("strong", {}, player.name), player.gold_at_15 !== null && h("b", { class: player.gold_at_15 >= 0 ? "up" : "down", title: "Gold against their lane at 15 minutes, on average" }, `${player.gold_at_15 >= 0 ? "+" : "−"}${Math.abs(Math.round(player.gold_at_15))}`)),
            h("small", {}, scouted.ranked ? `${player.games} ranked games this season` : `${player.games} games, ${player.pool.length} champions`),
            h(
              "ul",
              {},
              player.pool.slice(0, POOL_SHOWN).map((pick) =>
                h("li", {}, h("button", { class: chosen.has(pick.champion) ? "banned" : "", title: chosen.has(pick.champion) ? `Remove ${pick.champion} from your bans` : `Ban ${pick.champion}`, onclick: () => toggleBan(pick.champion) }, championIcon(pick.champion), h("span", {}, pick.champion), h("small", {}, `${pick.games}×`), h("b", { class: pick.won / pick.games >= 0.5 ? "up" : "down" }, percent(pick.won / pick.games)))),
              ),
            ),
          ),
        ),
      );
    }

    function drawScout(latest) {
      const { bans: own, banned_against: against, first_picks: opening, record, sides, form, gold_at_15: gold, firsts, insights } = scouted;
      const figure = (value, label) => h("div", {}, h("b", { class: "grain" }, value), h("small", {}, label));
      const side = (name) => (sides[name].games ? `${sides[name].won}–${sides[name].games - sides[name].won}` : "–");
      numbers.replaceChildren(
        figure(percent(record.won / record.games), `won of ${record.games} games`),
        figure(side("blue"), "on blue side"),
        figure(side("red"), "on red side"),
        ...(gold === null ? [] : [figure(points(gold / 100, 0).replace("+0", "0"), "gold lead at 15 minutes")]),
        ...(firsts.tower === undefined ? [] : [figure(percent(firsts.tower), "get the first tower")]),
        ...(firsts.dragon === undefined ? [] : [figure(percent(firsts.dragon), "get the first dragon")]),
        h("div", {}, h("span", { class: "form", role: "img", "aria-label": `Latest results, newest first: ${form.map((won) => (won ? "won" : "lost")).join(", ")}` }, form.map((won) => h("i", { class: won ? "won" : "" }))), h("small", {}, "latest games, newest first")),
      );
      findings.replaceChildren(
        ...TONES.map(([tone, name]) => {
          const found = insights.filter((insight) => insight.tone === tone);
          return found.length ? h("section", { class: `tile ${tone}` }, h("h3", {}, name), h("ul", {}, found.map((insight) => h("li", {}, insight.text)))) : null;
        }).filter(Boolean),
      );
      if (!insights.length) findings.replaceChildren(h("p", { class: "soft" }, "Nothing stands out yet. With more games, clear habits appear here."));
      const counted = (name, list) => h("div", {}, h("h3", {}, name), h("div", {}, list.slice(0, 7).map(([champion, count]) => h("span", { title: `${champion}: ${count} of ${record.games} games` }, championIcon(champion, { title: null }), h("b", {}, count)))));
      habits.replaceChildren(counted("They ban", own), counted("Others ban against them", against), counted("They pick first", opening));
      habits.hidden = false;
      const lost = latest.filter((game) => game.teams[game.winner].name !== prep().opponent);
      games.replaceChildren(...[...lost, ...latest.filter((game) => !lost.includes(game))].slice(0, 6).map((game) => proGame(game)));
    }

    const pools = squad?.pools ?? {};
    function drawRisks(found) {
      if (!Object.values(pools).some((pool) => pool.length)) return risks.replaceChildren(h("p", { class: "soft" }, "Add your players' champions in ", h("a", { href: "#/team" }, "My team"), ", and this shows where they have the answer."));
      risks.replaceChildren(
        found.length
          ? h("ul", { class: "risks" }, found.slice(0, 8).map((risk) => h("li", {}, h("a", { href: `#/matchup/${risk.role}/${encodeURIComponent(risk.mine)}/${encodeURIComponent(risk.theirs)}`, title: "Study this matchup" }, roleIcon(risk.role), championIcon(risk.mine), h("span", {}, `${risk.mine} into ${risk.theirs}`, h("small", {}, `${risk.player} played it ${risk.played} times. ${risk.mine} won ${risk.record.won} of ${risk.record.games} in pro play.`)), championIcon(risk.theirs)))))
          : h("p", { class: "soft" }, "None of your champions has a clear problem with what they play."),
      );
    }

    /** For teams without professional games: their Riot IDs lead to their ranked champions. */
    function playersForm() {
      const known = prep().players ?? {};
      return h(
        "form",
        { class: "tile stack their-players", onsubmit: (event) => { event.preventDefault(); scoutThem(); } },
        h("h2", {}, "Who are their players?"),
        h("p", { class: "soft" }, `${title(prep().opponent)} has no games in the pro library. With their Riot IDs, OP.GG says what each of them plays in ranked this season.`),
        h("div", {}, ROLES.map((role) => h("label", {}, roleIcon(role), h("input", { name: role, value: known[role] ?? "", placeholder: "Name#TAG", "aria-label": `${title(role)} player`, maxlength: 40, onchange: (event) => change({ players: { ...prep().players, [role]: event.target.value.trim() } }) })))),
        h("div", { class: "bar-row" }, h("select", { "aria-label": "Server", onchange: (event) => change({ region: event.target.value }) }, REGIONS.map((name) => h("option", { selected: name === (prep().region ?? "EUW") }, name))), h("button", { class: "primary" }, "Scout them")),
      );
    }

    async function scoutThem() {
      players.replaceChildren(loading("Asking OP.GG about their ranked games"));
      try {
        const answer = await scoutPlayers(prep(), pools);
        if (gone) return;
        scouted = { ...answer, ranked: true };
        face(answer.targets);
        drawPlayers();
        drawBans();
        drawRisks(answer.risks);
        if (answer.missing.length) toast(`OP.GG has no ranked games this season for ${answer.missing.join(", ")}`);
      } catch (error) {
        players.replaceChildren();
        toast(error.message);
      }
    }

    let collected = -1;
    const watchJungler = () => poll((options) => send(`scout/${encodeURIComponent(prep().opponent)}/jungler`, {}, options), showJungler, () => !gone);

    function showJungler({ jungler: found, done }) {
      const paths = (found?.games ?? []).filter((game) => game.jungle);
      // Drawn again only for more games, so a path somebody is looking at stays.
      if (!paths.length || (found.games.length === collected && !done)) return;
      collected = found.games.length;
      const who = scouted.players.find((p) => p.role === "jungle")?.name ?? "Their jungler", holder = h("div");
      const show = (game, side) => exchange(holder, [clearView(found.clears, game)], { side });
      jungler.hidden = false;
      jungler.replaceChildren(
        h("h2", {}, `Where ${who} goes`),
        h("p", { class: "soft" }, `From ${found.games.length} recent games${done ? "" : ", still collecting"}. Choose one to see its path.`),
        choices("Game", paths.map((game) => [game.game_id, `${game.jungle.champion}${game.lane.won ? "" : ", lost"}`]), paths[0].game_id, (key, side) => show(paths.find((game) => game.game_id === key), side)),
        holder,
      );
      show(paths[0]);
    }

    function scrims() {
      const rows = h("ul", { class: "scrims" });
      const draw = () =>
        rows.replaceChildren(
          ...prep().scrims.map((scrim, i) => h("li", {}, h("time", {}, scrim.day), h("b", {}, `${scrim.ours}–${scrim.theirs}`), h("span", {}, scrim.note), h("button", { "aria-label": "Remove this scrim", onclick: () => { change({ scrims: prep().scrims.filter((_, k) => k !== i) }); draw(); } }, "×"))),
        );
      const form = h(
        "form",
        { class: "bar-row", onsubmit: (event) => {
          event.preventDefault();
          const data = new FormData(form);
          change({ scrims: [{ day: data.get("day"), ours: Number(data.get("ours")), theirs: Number(data.get("theirs")), note: data.get("note").trim() }, ...prep().scrims] });
          form.reset();
          draw();
        } },
        h("input", { type: "date", name: "day", required: true, "aria-label": "Day", value: new Date().toLocaleDateString("sv") }),
        h("input", { type: "number", name: "ours", min: 0, max: 20, value: 0, "aria-label": "Games we won", style: "width:74px" }),
        h("input", { type: "number", name: "theirs", min: 0, max: 20, value: 0, "aria-label": "Games they won", style: "width:74px" }),
        h("input", { name: "note", maxlength: 200, placeholder: "What we learned", "aria-label": "What we learned", style: "flex:1" }),
        h("button", {}, "Add scrim"),
      );
      draw();
      return h("div", { class: "stack", style: "gap:10px" }, form, rows);
    }

    page.replaceChildren(
      h(
        "div",
        { class: "page prep" },
        (head = h(
          "header",
          { class: "lead" },
          h("div", {}, h("p", { class: "when" }, whenText(prep().day)), h("h1", { class: "big", "data-fly": `name-${prep().opponent}` }, prep().opponent)),
          h(
            "div",
            { class: "bar-row" },
            others.length > 0 && h("select", { "aria-label": "Switch opponent", onchange: (event) => event.target.value && (location.hash = `#/prep/${event.target.value}`) }, h("option", { value: "" }, "Switch opponent"), others.map(([key, other]) => h("option", { value: key }, other.opponent))),
            h("input", { type: "date", value: prep().day ?? "", "aria-label": "Match day", onchange: (event) => { change({ day: event.target.value || null }); page.querySelector(".when").textContent = whenText(prep().day); } }),
            h("select", { "aria-label": "Length", onchange: (event) => change({ best_of: Number(event.target.value) }) }, [1, 3, 5].map((n) => h("option", { value: n, selected: n === prep().best_of }, `Best of ${n}`))),
            h("button", { onclick: () => print() }, "Print"),
            h("button", { onclick: async () => { if (await ask(`Delete the prep for ${prep().opponent}?`, { detail: "This can't be undone. Draft plans and plays stay.", yes: "Delete it" })) { clearTimeout(saving); await deletePrep(id); location.hash = "#/prep"; } } }, "Delete"),
          ),
        )),
        steps,
        h("section", { id: "step-scout", class: "stack" }, numbers, findings, players, habits),
        jungler,
        h("section", { id: "step-bans", class: "tile stack" }, h("h2", {}, "Bans"), bans),
        h("div", { class: "split even" }, h("section", { id: "step-draft", class: "tile stack" }, h("h2", {}, "Draft plan"), h("p", { class: "soft" }, "A fearless series with both teams filled in. Your pool is marked while you draft."), h("div", { class: "bar-row" }, h("button", { class: "primary", onclick: () => openPlan(id) }, "Open the draft plan"))), h("section", { id: "step-lanes", class: "tile stack" }, h("h2", {}, "Where they have the answer"), risks)),
        h("section", { id: "step-plays", class: "tile stack" }, h("h2", {}, "Plays on the map"), plays),
        h("div", { class: "split even" }, h("section", { class: "tile stack" }, h("h2", {}, "Notes"), h("textarea", { rows: 9, maxlength: 20000, placeholder: "Game plan, calls, reminders. Saves by itself.", "aria-label": "Notes", oninput: (event) => change({ notes: event.target.value }), value: prep().notes })), h("section", { class: "tile stack" }, h("h2", {}, "Scrims"), scrims())),
        h("section", { class: "stack" }, h("h2", {}, "Watch how they lose"), games),
      ),
    );
    drawSteps();
    drawBans();

    api("plays").then(({ plays: saved }) => {
      const mine = Object.entries(saved).filter(([, play]) => play.opponent === prep().opponent);
      plays.replaceChildren(...mine.map(([key, play]) => h("a", { class: "button", href: `#/playbook/${key}` }, play.name)), h("a", { class: "button", href: `#/playbook/new/${encodeURIComponent(prep().opponent)}` }, "Draw a new play"));
    });

    api(`scout/${encodeURIComponent(prep().opponent)}`)
      .then((answer) => {
        if (gone) return;
        scouted = answer.scout;
        face(scouted.targets);
        drawScout(answer.latest);
        drawPlayers();
        drawBans();
        send(`scout/${encodeURIComponent(prep().opponent)}/risks`, { pools }).then((found) => drawRisks(found.risks));
        watchJungler();
      })
      .catch(() => {
        findings.replaceChildren(playersForm());
        games.parentNode.hidden = true;
        risks.replaceChildren(h("p", { class: "soft" }, "Add their players above to see this."));
        if (Object.values(prep().players ?? {}).some(Boolean)) scoutThem();
      });
  }
}
