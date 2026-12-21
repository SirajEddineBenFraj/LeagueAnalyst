// The map page: both teams, the map or video, the timeline and the turning points, all in step.

import { createChart } from "./chart.js";
import { championIcon, h, mmss, percent, points, SIDES, thousands } from "./core.js";
import { createMap } from "./map.js";
import { gainer, headline, momentView, swingOf, whyView } from "./moments.js";

const SPEEDS = [1, 4, 8, 16];
const SMALLEST_TURN = 0.02;
const MOST_TURNS = 6;

export function mapView(game, teams, mine, name) {
  const { timeline, blue_win_probability: chances, moments, log } = game;
  const start = timeline[0].clock;
  const end = timeline.at(-1).clock;
  const turning = [...moments]
    .sort((a, b) => Math.abs(swingOf(b)) - Math.abs(swingOf(a)))
    .slice(0, MOST_TURNS)
    .filter((moment) => Math.abs(swingOf(moment)) >= SMALLEST_TURN);
  const inOrder = [...turning].sort((a, b) => a.start - b.start);

  let clock = start;
  let speed = 4;
  let playing = false;
  let selected = turning[0] ?? null;
  let lastFrame = 0;
  let frame = 0;

  const map = createMap(game, mine);
  const video = game.video && h("video", { src: `/video/${encodeURIComponent(name)}`, preload: "metadata", muted: true });
  const clockText = h("b", { class: "clock" });
  const feed = h("ol", { class: "feed" });
  const rosters = Object.fromEntries(SIDES.map((side) => [side, h("section", { class: `roster ${side}` })]));
  const detail = h("aside", { class: "panel" });
  const chart = createChart(game, turning, (second) => seek(second), (moment) => seek(moment.start, moment));
  const playButton = h("button", { class: "primary", onclick: () => play(!playing) }, "Play");
  const speedButton = h("button", { "aria-label": "Speed", onclick: nextSpeed }, `${speed}×`);

  function indexAt(second) {
    return Math.max(0, timeline.findLastIndex((snapshot) => snapshot.clock <= second));
  }

  function draw() {
    const index = indexAt(clock);
    const now = timeline[index];
    const next = timeline[Math.min(index + 1, timeline.length - 1)];
    const share = next.clock > now.clock ? Math.min(1, (clock - now.clock) / (next.clock - now.clock)) : 0;
    map.show(clock, now, next, share);
    chart.move(clock, chances[index]);
    clockText.textContent = mmss(clock);
    for (const side of SIDES) drawRoster(side, now, side === "blue" ? chances[index] : 1 - chances[index]);
    const recent = log.filter((entry) => entry.clock <= clock && clock - entry.clock < 15).slice(-4);
    feed.replaceChildren(...recent.map(feedLine));
  }

  function feedLine(entry) {
    const what =
      entry.kind !== "kill"
        ? `took ${entry.count > 1 ? `${entry.count} ${entry.kind}s` : `${entry.kind === "inhibitor" ? "an" : "a"} ${entry.kind}`}`
        : entry.victim
          ? "killed"
          : `got ${entry.count > 1 ? `${entry.count} kills` : "a kill"}`;
    return h(
      "li",
      { class: entry.side },
      entry.killer ? championIcon(entry.killer) : h("span", {}, teams[entry.side]),
      h("span", {}, what),
      entry.victim && championIcon(entry.victim),
    );
  }

  function drawRoster(side, now, chance) {
    const team = now[side];
    const taken = [`${thousands(team.gold)} gold`, `${team.kills} kills`, `${team.towers} towers`, `${team.dragons} dragons`];
    if (team.barons) taken.push(`${team.barons} baron${team.barons > 1 ? "s" : ""}`);
    const players = now.players.filter((player) => player.side === side);
    rosters[side].replaceChildren(
      h("header", {}, h("strong", {}, teams[side]), h("b", {}, percent(chance))),
      h("p", {}, taken.join(" · ")),
      ...(players.length ? players.map(playerLine) : game.draft[side].champions.map(({ champion }) => playerLine({ champion, alive: true }))),
    );
  }

  function playerLine(player) {
    return h(
      "div",
      { class: `player${player.alive ? "" : " dead"}${player.champion === mine ? " mine" : ""}` },
      championIcon(player.champion, { loading: "eager" }),
      h("span", {}, h("strong", {}, player.champion), player.level && h("small", {}, `Level ${player.level} · ${player.cs} CS`)),
      player.level && h("span", {}, h("b", {}, `${player.kills}/${player.deaths}/${player.assists}`), h("small", {}, thousands(player.gold))),
    );
  }

  function drawDetail() {
    detail.replaceChildren(
      whyView(game, teams),
      h("h2", {}, "Turning points"),
      turning.length
        ? h("ol", { class: "turning" }, turning.map(turningLine))
        : h("p", {}, "No single moment moved this game by much."),
      ...(selected ? [momentView(selected, game, teams)] : []),
    );
  }

  function turningLine(moment) {
    return h(
      "li",
      {},
      h(
        "button",
        { class: gainer(moment), "aria-pressed": String(moment === selected), onclick: () => seek(moment.start, moment) },
        h("time", {}, mmss(moment.start)),
        h("span", {}, headline(moment, teams)),
        h("b", {}, points(Math.abs(swingOf(moment)), 0)),
      ),
    );
  }

  function seek(second, moment) {
    clock = Math.min(end, Math.max(start, second));
    if (video) {
      const snapshot = timeline[indexAt(clock)];
      video.currentTime = snapshot.video_second + clock - snapshot.clock;
    }
    if (moment) {
      selected = moment;
      chart.select(moment);
      drawDetail();
    }
    draw();
  }

  function tick(time) {
    if (!playing) return;
    if (video) {
      const index = Math.max(0, timeline.findLastIndex((t) => t.video_second <= video.currentTime));
      // The clock stands still while the broadcast shows a replay.
      clock = Math.min(end, timeline[index].clock + Math.min(2, video.currentTime - timeline[index].video_second));
    } else {
      clock = Math.min(end, clock + ((time - lastFrame) / 1000) * speed);
    }
    lastFrame = time;
    draw();
    if (clock >= end) play(false);
    else frame = requestAnimationFrame(tick);
  }

  function play(on) {
    if (on && clock >= end) seek(start);
    playing = on;
    playButton.textContent = on ? "Pause" : "Play";
    if (video && on) video.play();
    if (video && !on) video.pause();
    lastFrame = performance.now();
    if (on) frame = requestAnimationFrame(tick);
  }

  function nextSpeed() {
    speed = SPEEDS[(SPEEDS.indexOf(speed) + 1) % SPEEDS.length];
    speedButton.textContent = `${speed}×`;
  }

  function step(direction) {
    const target =
      direction > 0
        ? inOrder.find((moment) => moment.start > clock + 1)
        : inOrder.findLast((moment) => moment.start < clock - 1);
    if (target) seek(target.start, target);
  }

  function onkey(event) {
    if (event.target.closest("input, select, button, a")) return;
    if (event.key === " ") {
      event.preventDefault();
      play(!playing);
    }
    if (event.key === "ArrowRight") seek(clock + 10);
    if (event.key === "ArrowLeft") seek(clock - 10);
  }

  const node = h(
    "div",
    { class: "map-view" },
    h("div", { class: "rosters" }, rosters.blue, rosters.red),
    h("div", { class: `centre${video ? " with-video" : ""}` }, video, h("div", { class: "stage" }, map.node, clockText, feed)),
    detail,
    h(
      "div",
      { class: "timeline" },
      h(
        "div",
        { class: "controls" },
        playButton,
        video ? null : speedButton,
        h("button", { onclick: () => step(-1), title: "Previous turning point" }, "‹ Turn"),
        h("button", { onclick: () => step(1), title: "Next turning point" }, "Turn ›"),
      ),
      chart.node,
    ),
  );

  addEventListener("keydown", onkey);
  const resized = new ResizeObserver(() => {
    chart.draw();
    draw();
  });
  resized.observe(chart.node);
  drawDetail();
  if (selected) seek(selected.start, selected);
  else draw();

  return {
    node,
    seek,
    stop() {
      playing = false;
      cancelAnimationFrame(frame);
      removeEventListener("keydown", onkey);
      resized.disconnect();
    },
  };
}
