// One player for files on this computer and for YouTube, so the pages don't need to know which it is.

import { h } from "./core.js";

let library;
const youtube = () =>
  (library ??= new Promise((resolve, reject) => {
    globalThis.onYouTubeIframeAPIReady = () => resolve(globalThis.YT);
    document.head.append(h("script", { src: "https://www.youtube.com/iframe_api", onerror: () => reject(new Error("YouTube could not be reached")) }));
  }));

function filePlayer(source) {
  const video = h("video", { src: source, preload: "metadata", controls: true });
  return {
    node: video,
    seek: (second) => (video.currentTime = second),
    play: () => video.play(),
    pause: () => video.pause(),
    time: () => video.currentTime,
    state: () => (video.paused ? "paused" : "playing"),
    stop: () => video.pause(),
  };
}

function youtubePlayer(videoId, start) {
  const target = h("div");
  const node = h("div", { class: "frame" }, target);
  let player = null, wanted = Math.max(0, Math.floor(start)), playing = false, gone = false;
  youtube()
    .then((YT) => {
      if (gone) return;
      const made = new YT.Player(target, {
        width: "100%",
        height: "100%",
        videoId,
        host: "https://www.youtube-nocookie.com",
        playerVars: { start: wanted, rel: 0, playsinline: 1 },
        events: {
          onReady: () => {
            player = made;
            if (playing) {
              player.seekTo(wanted, true);
              player.playVideo();
            }
          },
          onError: () => node.replaceChildren(h("p", { style: "padding:24px" }, "This video can't play here. ", h("a", { href: `https://youtu.be/${videoId}?t=${Math.floor(wanted)}`, target: "_blank", rel: "noreferrer" }, "Open it on YouTube"))),
        },
      });
    })
    .catch((error) => node.replaceChildren(h("p", { style: "padding:24px" }, error.message)));
  return {
    node,
    seek(second) {
      wanted = Math.max(0, second);
      player?.seekTo(wanted, true);
    },
    play() {
      playing = true;
      player?.playVideo();
    },
    pause() {
      playing = false;
      player?.pauseVideo();
    },
    time: () => player?.getCurrentTime?.() ?? wanted,
    /** Undefined while it loads, because then it is neither. */
    state: () => ({ 0: "paused", 1: "playing", 2: "paused" })[player?.getPlayerState?.()],
    stop() {
      gone = true;
      player?.destroy();
    },
  };
}

export const createPlayer = ({ file, videoId, start = 0 }) => (videoId ? youtubePlayer(videoId, start) : filePlayer(file));
