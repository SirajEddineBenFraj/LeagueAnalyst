// The opponents being prepared for, and your own team. Shared by the home page, the menu and the draft room.

import { api, art, h, send, store, toast } from "./core.js";

/** What a full preparation has, in the order a coach would do it. */
export const STEPS = [
  ["scout", "Scout them"],
  ["bans", "Choose bans"],
  ["draft", "Plan the draft"],
  ["lanes", "Study the lanes"],
  ["plays", "Draw the plays"],
];

let known = null;

/** Every prep and your squad. Asked for once, and then kept up to date here. */
export async function loadPreps() {
  if (!known) {
    const [preps, squads] = await Promise.all([api("preps"), api("squads")]);
    known = { preps: preps.preps, squad: squads.squads.mine ?? null };
  }
  return known;
}

export const REGIONS = ["EUW", "EUNE", "NA", "KR", "BR", "LAN", "LAS", "TR", "OCE", "JP", "RU", "ME", "SG", "TW", "VN"];

/** What five Riot IDs play in ranked, and which of your champions that beats. */
export const scoutPlayers = ({ players, region }, pools = {}) => send("scout/players", { players, region, pools });

/** Their players and the champions worth banning, from professional games or from ranked. */
export function scoutOf(prep) {
  const { opponent, players = {}, region } = prep, key = JSON.stringify([opponent, players, region]);
  if (!scouts.has(key)) {
    const asked = Object.values(players).some(Boolean) ? scoutPlayers(prep) : api(`scout/${encodeURIComponent(opponent)}`).then(({ scout }) => scout);
    scouts.set(key, asked);
    asked.catch(() => scouts.delete(key));
  }
  return scouts.get(key);
}
const scouts = new Map();

/** An opponent, with the champion they are most dangerous on. */
export function opponentCard(id, prep) {
  const card = h(
    "a",
    { class: "tile opponent", href: `#/prep/${id}` },
    h("small", {}, `${whenText(prep.day)}, best of ${prep.best_of}`),
    h("strong", { "data-fly": `name-${prep.opponent}` }, prep.opponent),
    h("span", { class: "steps-done", role: "img", "aria-label": `${prep.done.length} of ${STEPS.length} steps done` }, STEPS.map(([step, name]) => h("i", { class: prep.done.includes(step) ? "done" : null, title: name }))),
  );
  scoutOf(prep)
    .then(({ targets: [target] }) => target && card.prepend(art(target.champion, "red", { class: "art lit", "data-fly": `art-${target.champion}` })))
    .catch(() => {});
  return card;
}

export const activeId = () => store.get("prep", null);
export function setActive(id) {
  store.set("prep", id);
  dispatchEvent(new Event("prepchange"));
}

export async function savePrep(id, prep) {
  known.preps[id] = prep;
  dispatchEvent(new Event("prepchange"));
  await api(`preps/${id}`, { method: "PUT", json: prep });
}

export async function deletePrep(id) {
  await api(`preps/${id}`, { method: "DELETE" });
  delete known.preps[id];
  if (activeId() === id) setActive(Object.keys(known.preps)[0] ?? null);
  dispatchEvent(new Event("prepchange"));
}

export async function saveSquad(squad) {
  known.squad = squad;
  await api("squads/mine", { method: "PUT", json: squad });
}

export function daysUntil(day) {
  if (!day) return null;
  const today = new Date();
  return Math.round((new Date(`${day}T00:00`) - new Date(today.getFullYear(), today.getMonth(), today.getDate())) / 86400000);
}

export function whenText(day) {
  const days = daysUntil(day);
  if (days === null) return "No date yet";
  if (days === 0) return "Today";
  if (days === 1) return "Tomorrow";
  return days > 0 ? `In ${days} days` : days === -1 ? "Yesterday" : `${-days} days ago`;
}

/** The match that is next: the soonest one that has not been played, then those without a date. */
export function inOrder(preps) {
  const rank = ({ day }) => {
    const days = daysUntil(day);
    return days === null ? 5000 : days >= 0 ? days : 10000 - days;
  };
  return Object.entries(preps).sort(([, a], [, b]) => rank(a) - rank(b));
}

export const newPrep = (opponent, day = null, length = 5) => ({ opponent, day, best_of: length, done: [], bans: [], notes: "", scrims: [], plan: null, players: {}, region: "EUW" });

/** Asks who the opponent is, and starts a prep for them. */
export function newPrepForm(state, onDone) {
  const id = `teams-${Math.random().toString(36).slice(2)}`;
  const team = h("input", { list: id, required: true, class: "who", maxlength: 80, placeholder: "Opponent, like T1", "aria-label": "Opponent" });
  const day = h("input", { type: "date", "aria-label": "Match day" });
  const length = h("select", { "aria-label": "Length" }, [1, 3, 5].map((n) => h("option", { value: n, selected: n === 5 }, `Best of ${n}`)));
  return h(
    "form",
    {
      class: "new-prep",
      onsubmit: async (event) => {
        event.preventDefault();
        const typed = team.value.trim();
        const opponent = state.teams.find((t) => t.name.toLowerCase() === typed.toLowerCase())?.name ?? typed;
        const key = `prep-${Date.now().toString(36)}`;
        try {
          await loadPreps();
          await savePrep(key, newPrep(opponent, day.value || null, Number(length.value)));
          setActive(key);
          onDone(key);
        } catch (error) {
          toast(error.message);
        }
      },
    },
    team,
    h("datalist", { id }, state.teams.map((t) => h("option", { value: t.name }))),
    day,
    length,
    h("button", { class: "primary" }, "Start preparing"),
  );
}

/** Opens the draft plan of a prep, and makes one with both teams filled in the first time. */
export async function openPlan(id) {
  const { preps, squad } = await loadPreps();
  const prep = preps[id];
  const plans = (await api("plans")).plans;
  let series = prep.plan && plans[prep.plan];
  let key = prep.plan;
  if (!series) {
    key = `plan-${id}`;
    series = {
      name: `Against ${prep.opponent}`.slice(0, 60),
      teams: [{ name: squad?.name || "Us", players: squad?.players ?? {} }, { name: prep.opponent, players: prep.players ?? {} }],
      best_of: prep.best_of, fearless: true,
      games: [{ champions: [], first_team_side: "blue", won_by_first_team: null, note: "" }],
    };
    await api(`plans/${key}`, { method: "PUT", json: series });
    await savePrep(id, { ...prep, plan: key });
  }
  const { name, teams, best_of, fearless, games } = series;
  store.set("series", { id: key, series: { name, teams, best_of, fearless, games }, number: 0 });
  location.hash = "#/draft";
}
