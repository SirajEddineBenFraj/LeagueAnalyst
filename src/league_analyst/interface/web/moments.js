// Explains turning points: what happened, what it changed, and whether the fight was worth it.

import { h, mmss, percent, points } from "./core.js";

export const other = (side) => (side === "blue" ? "red" : "blue");
export const swingOf = (moment) => moment.after - moment.before;
export const gainer = (moment) => (swingOf(moment) >= 0 ? "blue" : "red");
const chanceFor = (side, blue) => (side === "blue" ? blue : 1 - blue);

export function headline(moment, teams) {
  const side = gainer(moment);
  const [ours, theirs] = [moment.kills[side], moment.kills[other(side)]];
  const parts = [];
  if (ours + theirs > 0) parts.push(`${ours >= theirs ? "win" : "lose"} a ${ours}–${theirs} fight`);
  if (moment.objectives[side]) parts.push(`take ${moment.objectives[side]}`);
  return `${teams[side]} ${parts.join(" and ") || "pull ahead"}`;
}

/** Splits the winner's path from the start of the game to the end into its causes. */
export function whyView(game, teams) {
  const { start, fights, objectives, farming } = game.breakdown;
  const final = game.blue_win_probability.at(-1);
  const winner = game.winner ?? (final >= 0.5 ? "blue" : "red");
  const sign = winner === "blue" ? 1 : -1;
  const parts = [
    ["Fights", fights * sign],
    ["Objectives", objectives * sign],
    ["Farming and map pressure", farming * sign],
  ].sort((a, b) => b[1] - a[1]);
  const largest = Math.max(...parts.map(([, value]) => Math.abs(value)), 0.01);
  const [from, to] = [chanceFor(winner, start), chanceFor(winner, final)];
  return h(
    "section",
    { class: "why" },
    h("h1", {}, `Why ${teams[winner]} won`),
    h("p", {}, `Mostly ${parts[0][0].toLowerCase()}. Their chance went from ${percent(from)} to ${percent(to)}.`),
    parts.map(([label, value]) =>
      h(
        "div",
        { class: "bar" },
        h("span", {}, label),
        h("i", {}, h("em", { class: value >= 0 ? winner : other(winner), style: `width:${(Math.abs(value) / largest) * 100}%` })),
        h("b", {}, points(value, 0)),
      ),
    ),
  );
}

/** How often the losing team had to win this fight for taking it to be a good decision. */
function riskView(stake, side, teams) {
  const atStake = stake.if_blue_wins - stake.if_red_wins;
  if (Math.abs(atStake) < 0.02) return null;
  const blueNeeds = (stake.before - stake.if_red_wins) / atStake;
  const needed = Math.min(1, Math.max(0, side === "blue" ? blueNeeds : 1 - blueNeeds));
  const now = chanceFor(side, stake.before);
  const won = chanceFor(side, side === "blue" ? stake.if_blue_wins : stake.if_red_wins);
  const lost = chanceFor(side, side === "blue" ? stake.if_red_wins : stake.if_blue_wins);
  return h(
    "div",
    { class: "risk" },
    h("h3", {}, `Was this fight worth it for ${teams[side]}?`),
    h("div", { class: "gauge" }, h("i", { style: `width:${needed * 100}%` }), h("b", {}, `needed to win ${percent(needed)}`)),
    h(
      "p",
      {},
      `Winning it would have added ${percent(Math.max(0, won - now))}, and losing it cost ` +
        `${percent(Math.max(0, now - lost))}. It had to work ${percent(needed)} of the time to be worth taking.`,
    ),
  );
}

export function momentView(moment, game, teams) {
  const side = gainer(moment);
  const inside = game.findings.filter((f) => f.clock >= moment.start - 5 && f.clock <= moment.end);
  return h(
    "section",
    { class: "moment" },
    h("h2", {}, `${mmss(moment.start)}${moment.place ? ` near ${moment.place}` : ""}`),
    h(
      "p",
      { class: "shift" },
      teams[side],
      h("span", { class: "soft" }, percent(chanceFor(side, moment.before))),
      "→",
      h("b", { class: `grain ${side}` }, percent(chanceFor(side, moment.after))),
    ),
    moment.stake && riskView(moment.stake, other(side), teams),
    inside.map((finding) => findingView(finding, teams)),
  );
}

export function findingView(finding, teams, onclick) {
  const verdict = finding.verdict === "good" ? "▲ Good" : "◆ Questionable";
  return h(
    onclick ? "button" : "article",
    { class: `finding ${finding.verdict}`, onclick },
    h("small", {}, `${verdict}, ${teams[finding.side]}, ${mmss(finding.clock)}`),
    h("strong", {}, finding.title),
    h("span", {}, finding.reason),
    h("em", {}, finding.advice),
  );
}
