// Small helpers shared by every page.

export const SIDES = ["blue", "red"];
export const ROLES = ["top", "jungle", "mid", "bot", "support"];

/** Builds an element: h("a", { class: "x", onclick }, "text", child). Text is never read as HTML. */
export function h(tag, props = {}, ...children) {
  const node = document.createElement(tag);
  for (const [name, value] of Object.entries(props)) {
    if (value === undefined || value === null || value === false) continue;
    if (name.startsWith("on")) node[name] = value;
    else if (name === "style") node.style.cssText = value;
    else if (name === "value") node.value = value;
    else node.setAttribute(name, value === true ? "" : value);
  }
  node.append(...children.flat().filter((child) => child !== null && child !== undefined && child !== false));
  return node;
}

/** The same for SVG. */
export function s(tag, props = {}, ...children) {
  const node = document.createElementNS("http://www.w3.org/2000/svg", tag);
  for (const [name, value] of Object.entries(props)) {
    if (name.startsWith("on")) node[name] = value;
    else node.setAttribute(name, value);
  }
  node.append(...children.flat());
  return node;
}

export async function api(path, { method = "GET", json, body } = {}) {
  const headers = { "x-league-analyst": "1" };
  if (json) headers["content-type"] = "application/json";
  const response = await fetch(`/api/${path}`, { method, headers, body: json ? JSON.stringify(json) : body });
  const answer = await response.json();
  if (!response.ok) throw new Error(answer.error ?? "Something went wrong");
  return answer;
}

export const percent = (share, digits = 0) => `${(share * 100).toFixed(digits)}%`;
export const points = (share, digits = 1) => `${share >= 0 ? "+" : "−"}${Math.abs(share * 100).toFixed(digits)}`;
export const mmss = (second) => `${Math.floor(second / 60)}:${String(Math.floor(second % 60)).padStart(2, "0")}`;
export const thousands = (gold) => `${(gold / 1000).toFixed(1)}k`;
export const title = (text) => text.charAt(0).toUpperCase() + text.slice(1);

let keys = {};
export const learnChampions = (champions) => (keys = Object.fromEntries(champions.map((c) => [c.name, c.key])));
export const iconOf = (champion) => `/icons/${keys[champion] ?? "None"}.png`;
export const splashOf = (champion) =>
  `https://ddragon.leagueoflegends.com/cdn/img/champion/centered/${keys[champion] ?? "None"}_0.jpg`;

export function championIcon(champion, props = {}) {
  return h("img", { src: iconOf(champion), alt: champion, title: champion, loading: "lazy", ...props });
}

const GLYPHS = {
  top: "M4 4h16l-4 4H8v8l-4 4z",
  jungle: "M12 2c3 5 3 12 0 20-1-5-4-8-8-10 3 0 5 1 6 3 0-5-1-8-4-12 3 1 5 3 6 6 1-3 3-5 6-6-3 4-4 7-4 12 1-2 3-3 6-3-4 2-7 5-8 10",
  mid: "M4 20v-5L15 4h5v5L9 20z",
  bot: "M20 20H4l4-4h8V8l4-4z",
  support: "M12 4l3 4-2 12h-2L9 8zM8 8 1 6l5 7h3zM16 8l7-2-5 7h-3z",
};
export const roleIcon = (role) =>
  s("svg", { viewBox: "0 0 24 24", class: "role", role: "img", "aria-label": role }, s("path", { d: GLYPHS[role] }));

/** Dots that shrink row by row, so a picture dissolves instead of ending. */
function halftone() {
  const cell = 8, rows = 14;
  const dots = Array.from({ length: rows }, (_, row) => {
    const radius = 5.6 * (1 - row / rows);
    const shift = row % 2 ? cell / 2 : 0;
    return [-cell / 2, cell / 2, cell * 1.5]
      .map((x) => `<circle cx="${x + shift}" cy="${row * cell + cell / 2}" r="${radius.toFixed(2)}"/>`)
      .join("");
  }).join("");
  const svg = `<svg xmlns="http://www.w3.org/2000/svg" width="${cell}" height="${rows * cell}">${dots}</svg>`;
  return `url("data:image/svg+xml,${encodeURIComponent(svg)}")`;
}
document.documentElement.style.setProperty("--halftone", halftone());

export function toast(message) {
  document.querySelector(".toast")?.remove();
  const note = h("div", { class: "toast", role: "alert" }, message);
  document.body.append(note);
  setTimeout(() => note.remove(), 7000);
}
