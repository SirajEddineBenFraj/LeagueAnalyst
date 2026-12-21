// One lane matchup at the highest level: the numbers, the timings, and games to watch from both sides.

import { art, championField, choices, h, loading, mmss, percent, ROLES, roleIcon, s, send, store, title, toast } from "./core.js";
import { count, reveal, revealAll } from "./fx.js";
import { createMap } from "./map.js";
import { createPlayer } from "./video.js";

const CHECK_EVERY = 1000;
const LANE_SECONDS = 15 * 60;
const LEAD_IN = 8;

export function matchupPage(page, state, [role, me, them]) {
  const last = store.get("matchup", ["top", "K'Sante", "Rumble"]);
  [role, me, them] = [ROLES.includes(role) ? role : last[0], me ?? last[1], them ?? last[2]];
  store.set("matchup", [role, me, them]);
  let gone = false, player = null, playing = null, wanted = null, side = true;

  const go = (nextRole, nextMe, nextThem) => (location.hash = `#/matchup/${[nextRole, nextMe, nextThem].map(encodeURIComponent).join("/")}`);
  const inRole = state.champions.filter((c) => c.roles.includes(role));
  const share = h("output", { class: "grain melt" }, "…");
  const record = h("p", {}, "Looking through every pro game");
  const lessons = h("ol", { class: "lessons" });
  const bands = h("section", { class: "tile" });
  const timings = h("section", { class: "tile" });
  const clear = h("section", { class: "tile", hidden: role !== "jungle" });
  const screen = h("div", { class: "screen" });
  const pointers = h("div", { class: "pointers" });
  const games = h("div", { class: "clip-list dim" });
  const progress = h("div");
  const videos = h("section", { class: "tile stack" });

  page.replaceChildren(
    h(
      "div",
      { class: "page" },
      choices("Role", ROLES.map((r) => [r, roleIcon(r)]), role, (next) => {
        const fits = (name) => state.champions.find((c) => c.name === name)?.roles.includes(next);
        const popular = state.champions.filter((c) => c.roles[0] === next).sort((a, b) => b.games - a.games).map((c) => c.name);
        const mine = fits(me) ? me : popular[0];
        go(next, mine, fits(them) && them !== mine ? them : popular.find((name) => name !== mine));
      }),
      h(
        "header",
        { class: "versus", style: "display:grid" },
        art(me, "blue", { class: "art left lit" }),
        art(them, "red", { class: "art right lit" }),
        h("div", { class: "stack", style: "gap:10px" }, h("h1", {}, me), championField("Your champion", inRole, me, (name) => name !== them && go(role, name, them))),
        h("div", { class: "record" }, share, record),
        h("div", { class: "them stack", style: "gap:10px" }, h("h1", {}, them), championField("Their champion", inRole, them, (name) => name !== me && go(role, me, name))),
      ),
      h("div", { class: "bar-row" }, h("button", { onclick: () => go(role, them, me) }, "See it from the other side"), h("a", { class: "button", href: `#/champion/${[role, me, them].map(encodeURIComponent).join("/")}` }, `What to build as ${me}`)),
      h("div", { class: "split" }, h("section", { class: "tile" }, h("h2", { style: "margin-bottom:8px" }, `How ${me} wins this`), lessons), bands),
      timings,
      clear,
      h("section", { class: "stack" }, h("div", { class: "bar-row" }, h("h2", {}, "Watch it at the highest level"), choices("Result", [[true, `${me} won`], [false, `${them} won`]], side, (next) => { side = next; playing = null; drawGames(); })), progress, games, h("div", { class: "watch" }, screen, pointers)),
      videos,
      h("p", { class: "small" }, "Broadcasts choose what to show, so a lane is not always on screen at its key moments. Player videos below follow one player the whole time."),
    ),
  );

  let found = null;
  async function ask() {
    const answer = await send("matchups", { role, me, them });
    if (gone) return;
    const before = found?.games.length ?? -1;
    if (answer.matchup) {
      found = answer.matchup;
      // Every answer has new objects, and only the last one has the broadcasts.
      playing = found.games.find((game) => game.game_id === playing?.game_id) ?? null;
      if (found.games.length !== before || answer.done) draw(answer);
    }
    if (answer.error) progress.replaceChildren(h("p", { class: "hint" }, `${answer.error}. `, h("button", { onclick: async () => { await send("matchups", { role, me, them, again: true }); ask(); } }, "Try again")));
    else if (!answer.done) progress.replaceChildren(loading(`Studying games: ${found?.games.length ?? 0} of up to 8`));
    else progress.replaceChildren(...(found.games.length ? [] : [h("p", { class: "hint" }, answer.hasKey ? "No recorded game of this matchup was found, in pro play or in Challenger." : "No pro game of this matchup has shared data. With a free Riot key in data\\riot-key.txt, the best Challenger players' games are searched too.")]));
    if (!answer.done) setTimeout(ask, CHECK_EVERY);
  }

  function draw({ done }) {
    const { numbers, study, clears } = found;
    if (numbers.games) {
      count(share, (numbers.won / numbers.games) * 100, (value) => `${Math.round(value)}%`);
      record.textContent = `won by ${me}, in ${numbers.games.toLocaleString("en")} pro games`;
    } else {
      share.textContent = "–";
      record.textContent = "Never met in pro play since 2025";
    }
    if (lessons.shown !== found.lessons.join()) {
      lessons.shown = found.lessons.join();
      lessons.replaceChildren(...(found.lessons.length ? found.lessons.map((lesson) => h("li", {}, lesson)) : [h("li", { class: "soft" }, done ? "Too few games to be sure of a pattern." : "Waiting for the first games.")]));
      revealAll(lessons.children);
    }
    drawBands(numbers);
    drawTimings(study);
    if (role === "jungle") drawClear(clears);
    drawGames();
  }

  function drawBands({ bands: list, timed }) {
    bands.hidden = !list.length;
    if (!list.length) return;
    const name = ({ low, high }) => (low === null ? `Behind ${-high}+` : high === null ? `Ahead ${low}+` : low < 0 && high > 0 ? "Even" : low < 0 ? `Behind ${-high}–${-low}` : `Ahead ${low}–${high}`);
    bands.replaceChildren(
      h("h2", {}, "How much a lead is worth"),
      h("p", { class: "soft" }, `How often ${me} wins the game, by gold against ${them} at 15 minutes. ${timed} games.`),
      h(
        "div",
        { class: "bands dim" },
        list.map((band) => {
          const rate = band.games ? band.won / band.games : 0;
          return h("div", { title: `${band.won} of ${band.games} games won` }, h("i", { style: `height:${Math.max(2, rate * 100)}%` }), h("b", {}, band.games ? percent(rate) : "–"), h("small", {}, name(band)));
        }),
      ),
    );
  }

  function drawTimings({ breakpoints, games: watched }) {
    const early = breakpoints.filter((point) => Math.min(point.mine, point.theirs) < LANE_SECONDS);
    timings.hidden = !early.length;
    // Labels that would cover each other are left to the lessons and the pointers.
    const spaced = (key) => {
      let last = -99;
      return [...early].sort((a, b) => a[key] - b[key]).filter((point) => {
        const at = (point[key] / LANE_SECONDS) * 100;
        if (at > 99 || at - last < 7) return false;
        last = at;
        return true;
      });
    };
    const mark = (point, key, className) => h("span", { class: className, style: `left:${(point[key] / LANE_SECONDS) * 100}%` }, h("b", {}, mmss(point[key])), point.name);
    timings.replaceChildren(
      h("h2", {}, "When each side gets stronger"),
      h("p", { class: "soft" }, h("span", { class: "blue-ink" }, me), " above, ", h("span", { class: "red-ink" }, them), ` below. Averages of ${watched} watched games.`),
      h("div", { class: "marks" }, spaced("mine").map((point) => mark(point, "mine", "mine")), spaced("theirs").map((point) => mark(point, "theirs", "theirs"))),
    );
  }

  function drawClear(clears) {
    const game = playing ?? found.games.find((each) => each.jungle);
    if (!clears || !game?.jungle) return void (clear.hidden = true);
    clear.hidden = false;
    const steps = game.jungle.clear.slice(0, 5);
    const start = Object.entries(clears.starts)[0];
    const points = steps.map((step) => [step.x * 100, step.y * 100]);
    const lane = Object.entries(clears.lanes)[0];
    clear.replaceChildren(
      h("h2", {}, `How ${me} clears`),
      h(
        "div",
        { class: "split", style: "margin-top:14px" },
        h(
          "div",
          { class: "stack" },
          h(
            "ol",
            { class: "lessons" },
            [
              start && `${start[1]} of ${clears.games} start at the ${start[0]}.`,
              `${clears.camps.toFixed(1)} camps by the end of the first clear, on average.`,
              clears.level_four && `Level 4 at ${mmss(clears.level_four)}.`,
              clears.first_gank && `The first successful gank comes at ${mmss(clears.first_gank)} on average${lane ? `, most often ${lane[0]}` : ""}.`,
            ].filter(Boolean).map((line) => h("li", {}, line)),
          ),
          h("h3", {}, `${game.jungle.player} against ${game.teams[1]}`),
          h("p", {}, game.why.join(". ") + (game.why.length ? "." : "")),
          h("ol", { class: "lessons" }, game.jungle.moves.slice(0, 6).map((move) => h("li", {}, h("b", {}, mmss(move.clock)), ` ${move.what}${move.place ? `, ${move.place}` : ""}. `, move.reasons.length > 0 && h("span", { class: "soft" }, `Why: ${move.reasons.join(", ")}.`)))),
        ),
        h(
          "figure",
          { style: "margin:0" },
          h("div", { class: "clear-map" }, createMap({ log: [] }, null).node, s(
            "svg",
            { viewBox: "0 0 100 100", role: "img", "aria-label": "Where the jungler was at each full minute" },
            s("path", { d: `M${points.map((p) => p.join(" ")).join("L")}` }),
            ...points.flatMap(([x, y], i) => [s("circle", { cx: x, cy: y, r: 3 }), s("text", { x, y: y + 1.4 }, String(i + 1))]),
          )),
          h("small", {}, "Numbers are full minutes. Riot records positions once a minute, so the way in between is a straight line."),
        ),
      ),
    );
  }

  function drawGames() {
    if (!found) return;
    const shown = found.games.filter((game) => game.lane.won === side);
    playing ??= shown.find((game) => game.vod) ?? shown[0] ?? null;
    games.replaceChildren(
      ...(shown.length
        ? shown.map((game) =>
            h(
              "button",
              { "aria-pressed": String(game === playing), onclick: () => { playing = game; drawGames(); if (role === "jungle") drawClear(found.clears); } },
              h("strong", {}, `${game.lane.me.player} against ${game.lane.them.player}`),
              h("small", {}, `${game.teams.join(" v ")}, ${game.league}, ${game.played_at.slice(0, 10)}`),
              game.partners && h("small", {}, `with ${game.partners[0]}, into ${game.partners[1]}`),
            ),
          )
        : [h("p", { class: "soft" }, "No game with this result yet.")]),
    );
    const now = playing && `${playing.game_id}${playing.vod ? "" : " no video"}`;
    if (now === wanted) return;
    wanted = now;
    player?.stop();
    player = null;
    screen.hidden = pointers.hidden = !playing;
    if (!playing) return;
    if (playing.vod) player = createPlayer({ videoId: playing.vod.video_id, start: playing.vod.start_second + 60 });
    screen.replaceChildren(player?.node ?? h("p", { style: "padding:26px" }, "The broadcast link is still on its way, or this game has none."));
    pointers.replaceChildren(
      ...playing.pointers.map((pointer) =>
        h(
          "button",
          {
            class: pointer.good === null ? "" : pointer.good ? "good" : "bad", disabled: !player,
            onclick: (event) => {
              for (const each of pointers.children) each.setAttribute("aria-pressed", String(each === event.currentTarget));
              player.seek(pointer.video_second - LEAD_IN);
              player.play();
            },
          },
          h("time", {}, mmss(pointer.clock)),
          h("span", {}, pointer.text),
        ),
      ),
    );
    revealAll(pointers.children, 20);
  }

  async function drawVideos() {
    const subject = role === "jungle" && videos.clearOnly ? { role, me } : { role, me, them };
    const answer = await send("videos", subject);
    if (gone) return;
    const all = [...answer.pinned, ...answer.found.filter((video) => !answer.pinned.some((p) => p.video_id === video.video_id))];
    const frame = h("div", { class: "screen", style: "aspect-ratio:16/9", hidden: true });
    const jumps = h("div", { class: "pointers" });
    let own = null;
    const watch = (video, button) => {
      for (const each of clips.children) each.setAttribute("aria-pressed", String(each === button));
      own?.stop();
      own = createPlayer({ videoId: video.video_id, start: video.start_second });
      videos.stop = () => own.stop();
      frame.hidden = false;
      frame.replaceChildren(own.node);
      const pinned = answer.pinned.some((p) => p.video_id === video.video_id);
      const marks = found?.study.breakpoints.filter((point) => point.mine < LANE_SECONDS) ?? [];
      jumps.replaceChildren(
        h("p", { class: "small", style: "padding:4px 0 8px" }, "Press “Game starts here” when the game clock reads 0:00. The timings of this matchup then point into this video."),
        h("button", { onclick: () => save(`https://youtu.be/${video.video_id}`, own.time()) }, h("time", {}, "0:00"), "Game starts here"),
        ...marks.map((point) => h("button", { onclick: () => { own.seek(video.start_second + point.mine - LEAD_IN); own.play(); } }, h("time", {}, mmss(point.mine)), `${me}: ${point.name}, usually`)),
        pinned && h("button", { onclick: async () => { await send("videos/unpin", { ...subject, video: video.video_id }); drawVideos(); } }, h("time", {}, "×"), "Remove this video"),
      );
    };
    const clips = h("div", { class: "clip-list dim" }, all.map((video) => h("button", { onclick: (event) => watch(video, event.currentTarget) }, h("strong", {}, video.title), h("small", {}, [video.channel, video.published].filter(Boolean).join(", ")))));
    const link = h("input", { type: "url", placeholder: "Paste a YouTube link", "aria-label": "YouTube link", style: "flex:1", required: true });
    const save = async (address, start) => {
      try {
        await send("videos/pin", { ...subject, link: address, ...(start !== undefined && { start }) });
        toast("Saved to this matchup");
        videos.stop?.();
        await drawVideos();
      } catch (error) {
        toast(error.message);
      }
    };
    videos.replaceChildren(
      h("div", { class: "bar-row" }, h("h2", {}, "Follow one player"), role === "jungle" && choices("Kind", [[false, "This matchup"], [true, `${me}'s clear`]], Boolean(videos.clearOnly), (only) => { videos.clearOnly = only; videos.stop?.(); drawVideos(); })),
      h("p", { class: "soft" }, answer.hasKey ? "Videos that follow the player the whole game, from YouTube." : "Open the search, pick a video that follows the player, and paste its link here. It stays with this matchup. With a free YouTube key in data\\youtube-key.txt, videos are found for you."),
      clips,
      h("form", { class: "bar-row", onsubmit: (event) => { event.preventDefault(); save(link.value); } }, h("a", { class: "button primary", href: answer.page, target: "_blank", rel: "noreferrer" }, "Search YouTube"), link, h("button", {}, "Save video")),
      h("div", { class: "watch" }, frame, jumps),
    );
    if (all[0]) watch(all[0], clips.children[0]);
  }

  reveal(page.querySelector(".versus"), { duration: 340 });
  ask().catch((error) => progress.replaceChildren(h("p", { class: "hint" }, error.message)));
  drawVideos().catch((error) => videos.replaceChildren(h("h2", {}, "Follow one player"), h("p", {}, error.message)));
  return () => {
    gone = true;
    player?.stop();
    videos.stop?.();
  };
}
