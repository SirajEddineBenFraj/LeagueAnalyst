import { refresh } from "./app.js";
import { api, championIcon, h, percent, roleIcon, toast } from "./core.js";

const VIDEO = /\.(mp4|mkv|webm|mov|avi)$/i;

export function replaysPage(page, state) {
  const mine = state.replays.filter((replay) => replay.me);
  const won = mine.filter((replay) => replay.me.won).length;
  const others = state.reviewed.filter((name) => !state.replays.some((replay) => replay.game === name));
  const picker = h("input", { type: "file", accept: ".rofl,.mp4,.mkv,.webm,.mov,.avi", hidden: true, onchange: () => add(picker.files[0]) });
  const drop = h(
    "button",
    {
      class: "drop",
      onclick: () => picker.click(),
      ondragover: (event) => { event.preventDefault(); drop.classList.add("over"); },
      ondragleave: () => drop.classList.remove("over"),
      ondrop: (event) => { event.preventDefault(); drop.classList.remove("over"); add(event.dataTransfer.files[0]); },
    },
    h("strong", {}, "Drop a replay or a tournament video here"),
    h("span", {}, "A .rofl file from the League client, or an MP4, MKV or WebM recording of a broadcast"),
  );

  async function open(button, file) {
    button.disabled = true;
    try {
      const { game } = await api(`games/${encodeURIComponent(file)}`, { method: "POST" });
      location.hash = `#/game/${encodeURIComponent(game)}`;
    } catch (error) {
      button.disabled = false;
      toast(error.message);
    }
  }

  async function add(file) {
    if (!file) return;
    drop.disabled = true;
    drop.replaceChildren(h("strong", {}, `Adding ${file.name}…`));
    try {
      const added = await api(`uploads/${encodeURIComponent(file.name)}`, { method: "PUT", body: file });
      if (added.video) return askAboutVideo(added.file);
      await open(drop, added.file);
    } catch (error) {
      toast(error.message);
      replaysPage(page, state);
    }
  }

  function askAboutVideo(file) {
    const names = h("datalist", { id: "team-names" }, state.teams.map((team) => h("option", { value: team.name })));
    const field = (name, label, props = {}) => h("label", {}, label, h("input", { name, ...props }));
    const form = h(
      "form",
      { class: "video-form", onsubmit: (event) => { event.preventDefault(); start(new FormData(form)); } },
      h("h2", {}, "Which game is in this video?"),
      names,
      field("blue", "Blue side", { list: "team-names", required: true }),
      field("red", "Red side", { list: "team-names", required: true }),
      field("start", "Starts at, if it holds a whole series", { placeholder: "0:55:00", pattern: "(\\d+:)*\\d+" }),
      field("end", "Ends at", { placeholder: "1:35:00", pattern: "(\\d+:)*\\d+" }),
      h("button", { class: "primary" }, "Review this game"),
    );
    drop.replaceWith(form);

    async function start(data) {
      const seconds = (text) => text.split(":").reduce((total, part) => total * 60 + Number(part), 0);
      const json = { teams: { blue: data.get("blue"), red: data.get("red") }, start: seconds(data.get("start") || "0"), end: seconds(data.get("end") || "0") };
      const { game } = await api(`games/${encodeURIComponent(file)}`, { method: "POST", json });
      form.replaceChildren(h("h2", {}, "Watching the game…"), h("p", {}, "This takes a few minutes. You can use the draft room meanwhile."), h("progress"));
      const timer = setInterval(async () => {
        const job = await api(`jobs/${encodeURIComponent(game)}`).catch((error) => ({ done: true, error: error.message }));
        if (!job.done) return;
        clearInterval(timer);
        if (job.error) {
          toast(job.error);
          await refresh();
          if (form.isConnected) askAboutVideo(file);
        } else location.hash = `#/game/${encodeURIComponent(game)}`;
      }, 2000);
    }
  }

  function item({ file, game, me, champions, minutes, savedAt }) {
    const result = me ? (me.won ? "won" : "lost") : "";
    const show = (event) => (file ? open(event.currentTarget, file) : (location.hash = `#/game/${encodeURIComponent(game)}`));
    return h(
      "button",
      { class: `replay ${result}`, onclick: show },
      me ? championIcon(me.champion) : h("span", { class: "no-icon" }),
      h("span", {}, h("strong", {}, me?.champion ?? game), h("small", {}, me ? (me.won ? "Win" : "Loss") : file ? "Replay" : "Tournament video")),
      h("span", { class: "score-line" }, me && roleIcon(me.role), me && h("b", {}, me.score.join(" / "))),
      h("span", { class: "lineup" }, (champions ?? []).map((champion) => championIcon(champion))),
      h("small", {}, minutes ? `${minutes} min` : ""),
      h("small", {}, savedAt ?? ""),
    );
  }

  page.replaceChildren(
    h(
      "div",
      { class: "replays" },
      h("header", {}, h("h1", {}, "Replays"), mine.length > 0 && h("p", {}, `${mine.length} of your games found on this computer, ${percent(won / mine.length)} won`)),
      drop,
      picker,
      !state.hasKey &&
        h("p", { class: "hint" }, "Replays show the draft and how you compare with professionals. To see the map and turning points too, save a free Riot API key from developer.riotgames.com in data\\riot-key.txt."),
      h("div", { class: "list" }, others.map((game) => item({ game })), state.replays.map((replay) => item(replay))),
    ),
  );
}
