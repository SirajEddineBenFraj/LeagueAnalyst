// Watching a game: the video or the map, the timeline and the turning points, all in step.

import { createChart } from "./chart.js";
import { championIcon, h, mmss, percent, points, SIDES, store, thousands } from "./core.js";
import { count, reveal } from "./fx.js";
import { createMap } from "./map.js";
import { gainer, headline, momentView, swingOf, whyView } from "./moments.js";
import { createPlayer } from "./video.js";

const SPEEDS = [1, 4, 8, 16];
const SMALLEST_TURN = 0.02;
const MOST_TURNS = 6;
const LEAD_IN = 6;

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
  let shift = store.get(`sync-${name}`, 0);

  const map = createMap(game, mine);
  const video =
    game.vod || game.video
      ? createPlayer({ file: `/video/${encodeURIComponent(name)}`, videoId: game.vod?.video_id, start: secondOf(selected ? selected.start - LEAD_IN : start) })
      : null;
  const caption = h("div", { class: "caption" });
  const clockText = h("b", { class: "clock" });
  const feed = h("ol", { class: "feed" });
  const rosters = Object.fromEntries(SIDES.map((side) => [side, h("section", { class: `roster ${side}` })]));
  const chance = Object.fromEntries(SIDES.map((side) => [side, h("b", { class: `grain ${side}` })]));
  const detail = h("aside", { class: "panel" });
  const chart = createChart(game, turning, (second) => seek(second), (moment) => watch(moment));
  const playButton = h("button", { class: "primary", onclick: () => play(!playing) }, "Play");
  const speedButton = h("button", { "aria-label": "Speed", onclick: nextSpeed }, `${speed}×`);

  function indexAt(second) {
    return Math.max(0, timeline.findLastIndex((snapshot) => snapshot.clock <= second));
  }

  function secondOf(clockNow) {
    const snapshot = timeline[indexAt(clockNow)];
    return snapshot.video_second + clockNow - snapshot.clock + shift;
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
    drawFeed();
  }

  /** Only new lines slide in, so the ones that stay don't move. */
  function drawFeed() {
    const recent = log.filter((entry) => entry.clock <= clock && clock - entry.clock < 15).slice(-4);
    if (feed.shown?.length === recent.length && recent.every((entry, i) => entry === feed.shown[i])) return;
    feed.shown = recent;
    feed.replaceChildren(...recent.map((entry) => (entry.line ??= feedLine(entry))));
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

  function drawRoster(side, now, value) {
    count(chance[side], value * 100, (shown) => `${Math.round(shown)}%`);
    if (rosters[side].shown === now) return;
    rosters[side].shown = now;
    const team = now[side];
    const taken = [`${thousands(team.gold)} gold`, `${team.kills} kills`, `${team.towers} towers`, `${team.dragons} dragons`];
    if (team.barons) taken.push(`${team.barons} baron${team.barons > 1 ? "s" : ""}`);
    const players = now.players.filter((player) => player.side === side);
    rosters[side].replaceChildren(
      h("header", {}, h("strong", {}, teams[side]), chance[side]),
      h("p", {}, taken.join(", ")),
      ...(players.length ? players.map(playerLine) : game.draft[side].champions.map(({ champion }) => playerLine({ champion, alive: true }))),
    );
  }

  function playerLine(player) {
    return h(
      "div",
      { class: `player${player.alive ? "" : " dead"}${player.champion === mine ? " mine" : ""}` },
      championIcon(player.champion, { loading: "eager" }),
      h("span", {}, h("strong", {}, player.champion), player.level && h("small", {}, `Level ${player.level}, ${player.cs} CS`)),
      player.level && h("span", {}, h("b", {}, `${player.kills}/${player.deaths}/${player.assists}`), h("small", {}, thousands(player.gold))),
    );
  }

  function drawDetail() {
    detail.replaceChildren(
      ...(selected ? [momentView(selected, game, teams)] : []),
      h("h2", {}, "Turning points"),
      turning.length
        ? h("ol", { class: "turning dim" }, turning.map(turningLine))
        : h("p", {}, "No single moment moved this game by much."),
      whyView(game, teams),
    );
    if (selected) {
      caption.replaceChildren(
        h("strong", {}, headline(selected, teams)),
        h("span", {}, `${mmss(selected.start)}, worth ${points(Math.abs(swingOf(selected)), 0)} points of win chance`),
      );
      reveal(detail.firstChild, { duration: 240 });
      reveal(caption, { duration: 240 });
    }
  }

  function turningLine(moment) {
    return h(
      "li",
      {},
      h(
        "button",
        { class: gainer(moment), "aria-pressed": String(moment === selected), onclick: () => watch(moment) },
        h("time", {}, mmss(moment.start)),
        h("span", {}, headline(moment, teams)),
        h("b", {}, points(Math.abs(swingOf(moment)), 0)),
      ),
    );
  }

  /** Shows a moment from a few seconds before it, and starts the video. */
  function watch(moment) {
    seek(moment.start - (video ? LEAD_IN : 0), moment);
    if (video) play(true);
  }

  function seek(second, moment) {
    clock = Math.min(end, Math.max(start, second));
    video?.seek(secondOf(clock));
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
      const now = video.time() - shift;
      const index = Math.max(0, timeline.findLastIndex((t) => t.video_second <= now));
      // The clock stands still while a recorded broadcast shows a replay of something.
      clock = Math.min(end, timeline[index].clock + Math.min(game.vod ? 5 : 2, Math.max(0, now - timeline[index].video_second)));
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
    if (video) on ? video.play() : video.pause();
    lastFrame = performance.now();
    cancelAnimationFrame(frame);
    if (on) frame = requestAnimationFrame(tick);
  }

  function nextSpeed() {
    speed = SPEEDS[(SPEEDS.indexOf(speed) + 1) % SPEEDS.length];
    speedButton.textContent = `${speed}×`;
  }

  function step(direction) {
    const target =
      direction > 0
        ? inOrder.find((moment) => moment.start > clock + LEAD_IN + 1)
        : inOrder.findLast((moment) => moment.start < clock - 1);
    if (target) watch(target);
  }

  function nudge(seconds) {
    shift += seconds;
    store.set(`sync-${name}`, shift);
    video.seek(secondOf(clock));
  }

  function onkey(event) {
    if (event.target.closest("input, select, button, a, dialog")) return;
    if (event.key === " ") {
      event.preventDefault();
      play(!playing);
    }
    if (event.key === "ArrowRight") seek(clock + 10);
    if (event.key === "ArrowLeft") seek(clock - 10);
  }

  // YouTube doesn't allow anything on top of its player, so the explanation is under it.
  const screen =
    video &&
    h(
      "div",
      { class: "theatre" },
      h("div", { class: "screen" }, video.node),
      caption,
      game.vod &&
        h(
          "div",
          { class: "sync" },
          "Video off by a few seconds?",
          h("button", { title: "The video is ahead of the map", onclick: () => nudge(-2) }, "−2 s"),
          h("button", { title: "The video is behind the map", onclick: () => nudge(2) }, "+2 s"),
        ),
    );
  const stage = h("div", { class: "stage" }, map.node, clockText, feed);
  const node = h(
    "div",
    { class: `map-view${video ? " with-vod" : ""}` },
    ...(video
      ? [h("div", { class: "centre" }, screen), h("div", { class: "beside" }, stage, detail)]
      : [h("div", { class: "rosters" }, rosters.blue, rosters.red), h("div", { class: "centre" }, stage), detail]),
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
  // People also press play and pause on the video itself.
  const follow = setInterval(() => {
    const state = video?.state();
    if (state && (state === "playing") !== playing) play(state === "playing");
  }, 700);
  drawDetail();
  if (selected) {
    clock = Math.max(start, selected.start - (video ? LEAD_IN : 0));
    chart.select(selected);
  }
  draw();

  return {
    node,
    clock: () => clock,
    seek(second) {
      seek(second);
      if (video) play(true);
    },
    stop() {
      playing = false;
      clearInterval(follow);
      cancelAnimationFrame(frame);
      removeEventListener("keydown", onkey);
      resized.disconnect();
      video?.stop();
    },
  };
}

/** For games without a timeline: the broadcast alone. */
export function screenView(game) {
  const { video_id: videoId, draft_second: draft, start_second: begins } = game.vod;
  const player = createPlayer({ videoId, start: draft ?? begins });
  const go = (second) => {
    player.seek(second);
    player.play();
  };
  const node = h(
    "div",
    { class: "page" },
    h("div", { class: "screen", style: "aspect-ratio:16/9;max-width:1080px" }, player.node),
    h("div", { class: "bar-row" }, draft !== null && h("button", { onclick: () => go(draft) }, "Watch the draft"), h("button", { onclick: () => go(begins) }, "Watch the game"), h("span", { class: "soft" }, percent(1) && "Without Riot's data there are no turning points to jump to.")),
  );
  return { node, seek: go, stop: () => player.stop() };
}
