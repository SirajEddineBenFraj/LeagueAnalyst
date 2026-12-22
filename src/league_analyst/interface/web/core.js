// Small helpers shared by every page.

import { arriving, calm, dither, inView, lastPress, move, settle, slideTab, spot, spring } from "./fx.js";

export const SIDES = ["blue", "red"];
export const ROLES = ["top", "jungle", "mid", "bot", "support"];
const TINT = { blue: "#2f6fc4", red: "#c4364f", plain: "#6f7685" };
export const INK = { blue: [122, 180, 255], red: [255, 116, 138], plain: [214, 219, 229] };

/** Builds an element: h("a", { class: "x", onclick }, "text", child). Text is never read as HTML. */
export function h(tag, props = {}, ...children) {
  const node = document.createElement(tag);
  for (const [name, value] of Object.entries(props)) {
    if (value === undefined || value === null || value === false) continue;
    // A handler that gives back false would cancel the press, and with it the link or form that was pressed.
    if (name.startsWith("on")) node[name] = (event) => void value(event);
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

/** Answers the page that is being built can't do without. */
let needed = new Set();
export const newPage = () => (needed = new Set());
function need(answer) {
  const set = needed;
  set.add(answer);
  answer.catch(() => {}).finally(() => set.delete(answer));
  return answer;
}

/** Waits until a page has everything it asked for, with its pictures. Never longer than `most`. */
export async function complete(page, most) {
  const late = new Promise((resolve) => setTimeout(resolve, most)), mine = needed;
  const all = async () => {
    do {
      await Promise.allSettled([...mine]);
      // What was waiting for these answers runs first, and may ask for more.
      await new Promise((resolve) => setTimeout(resolve));
    } while (mine.size);
    const seen = [...page.querySelectorAll("img")].filter(inView);
    for (const image of seen) image.loading = "eager";
    await Promise.race([Promise.allSettled([...arriving, ...seen.map((image) => image.decode())]), new Promise((resolve) => setTimeout(resolve, 220))]);
  };
  await Promise.race([all(), late]);
}

/** `late` marks what a page can show without, and adds when it comes. */
export function api(path, { late, ...options } = {}) {
  const answer = request(path, options);
  return late ? answer : need(answer);
}

const CHECKS = [90, 150, 300, 600, 1000];
/**
 * Repeats a question until its work is done. Often at first, because most work is ready at once,
 * and a new page waits for those first answers.
 */
export async function poll(question, show, wanted) {
  let enough;
  need(new Promise((resolve) => (enough = resolve)));
  try {
    for (let i = 0; wanted(); i++) {
      const answer = await question({ late: true });
      if (!wanted()) return;
      show(answer);
      if (answer.done) return;
      if (i === 3) enough();
      await new Promise((resolve) => setTimeout(resolve, CHECKS[Math.min(i, CHECKS.length - 1)]));
    }
  } finally {
    enough();
  }
}

async function request(path, { method = "GET", json, body, root = "/api/", seat } = {}) {
  const headers = { "x-league-analyst": "1", ...(seat && { "x-seat": seat }) };
  if (json) headers["content-type"] = "application/json";
  const response = await fetch(`${root}${path}`, { method, headers, body: json ? JSON.stringify(json) : body });
  const answer = await response.json();
  if (!response.ok) throw new Error(answer.error ?? "Something went wrong");
  return answer;
}

export const percent = (share, digits = 0) => `${(share * 100).toFixed(digits)}%`;
export function points(share, digits = 1) {
  const size = Math.abs(share * 100).toFixed(digits);
  return Number(size) === 0 ? size : `${share > 0 ? "+" : "−"}${size}`;
}
export const mmss = (second) => `${Math.floor(second / 60)}:${String(Math.floor(second % 60)).padStart(2, "0")}`;
export const thousands = (gold) => `${(gold / 1000).toFixed(1)}k`;
export const title = (text) => text.charAt(0).toUpperCase() + text.slice(1);

export const send = (path, json, options = {}) => api(path, { method: "POST", json, ...options });

let keys = {};
let patch = "16.24.1";
export function learnChampions(champions, version) {
  keys = Object.fromEntries(champions.map((c) => [c.name, c.key]));
  patch = version ?? patch;
}
const DRAGON = "https://ddragon.leagueoflegends.com/cdn";
export const itemIcon = (id) => `${DRAGON}/${patch}/img/item/${id}.png`;
export const runeList = () => (runeList.answer ??= fetch(`${DRAGON}/${patch}/data/en_US/runesReforged.json`).then((r) => r.json()).then((styles) =>
  Object.fromEntries(styles.flatMap((style) => [style, ...style.slots.flatMap((slot) => slot.runes)]).map((rune) => [rune.id, { name: rune.name, icon: `${DRAGON}/img/${rune.icon}` }]))));
export const iconOf = (champion) => `/icons/${keys[champion] ?? "None"}.png`;
/** Riot spells one of these files differently from everywhere else. */
export const splashOf = (champion) =>
  `${DRAGON}/img/champion/centered/${(keys[champion] ?? "None").replace("Fiddlesticks", "FiddleSticks")}_0.jpg`;

export function championIcon(champion, props = {}) {
  return h("img", { src: iconOf(champion), alt: champion, title: champion, loading: "lazy", ...props });
}

/** Remembers what was drawn. What stays the same is not drawn again, so a picture never blinks. */
export function keeper() {
  const kept = new Map();
  return (what, make) => {
    const key = JSON.stringify(what);
    if (kept.size > 400) kept.clear();
    if (!kept.has(key)) kept.set(key, make());
    return kept.get(key);
  };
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

const WIDE = { width: 300, height: 126 };
export const TALL = { width: 88, height: 132, focus: 0.04, zoom: 1.2 };

/** Champion art in one colour, with pixels towards the bottom. Its full colours come out when it is picked or pointed at. */
export function art(champion, tone = "plain", { shape = WIDE, ...props } = {}) {
  const pixels = h("canvas", { class: "pixels", "aria-hidden": "true" });
  const source = splashOf(champion);
  const picture = `url("${source}")`;
  const plain = h("div", { class: "tone", style: `background-image:linear-gradient(${TINT[tone]} 0 0),${picture}` });
  const colour = h("div", { class: "colour", style: `background-image:${picture}` });
  dither(pixels, source, INK[tone], shape);
  return h("div", { class: "art", ...props }, plain, pixels, colour);
}

/** A row of choices where one is on. Calls back with the value of the one that was pressed. */
export function choices(label, options, chosen, onPick) {
  const bar = h("div", { class: "choices", role: "group", "aria-label": label });
  const pick = (value, button) => {
    const before = bar.querySelector('[aria-pressed="true"]');
    if (before === button) return;
    before?.setAttribute("aria-pressed", "false");
    button.setAttribute("aria-pressed", "true");
    slideTab(bar, spot(before), button);
    onPick(value, bar.contains(before) && before.compareDocumentPosition(button) & Node.DOCUMENT_POSITION_PRECEDING ? -1 : 1);
  };
  bar.append(
    ...options.map(([value, text]) =>
      h("button", { "aria-pressed": String(value === chosen), title: typeof text === "string" ? null : title(String(value)), onclick: (event) => pick(value, event.currentTarget) }, text),
    ),
  );
  return bar;
}

/** Everything with these letters in its name. "vi" finds Vi before Viego, and Viego before Anivia. */
export function named(words, list) {
  const wanted = words.trim().toLowerCase();
  const rank = ({ name }) => (name.toLowerCase() === wanted ? 0 : name.toLowerCase().startsWith(wanted) ? 1 : 2);
  return wanted ? list.filter(({ name }) => name.toLowerCase().includes(wanted)).sort((a, b) => rank(a) - rank(b)) : list;
}

/** A field that finds a champion by name. */
export function championField(label, champions, value, onPick) {
  const id = `list-${Math.random().toString(36).slice(2)}`;
  const field = h("input", {
    type: "search", list: id, value: value ?? "", placeholder: label, "aria-label": label,
    onchange: () => {
      const wanted = field.value.trim().toLowerCase();
      const found = champions.find((c) => c.name.toLowerCase() === wanted) ?? champions.find((c) => wanted && c.name.toLowerCase().startsWith(wanted));
      if (found) onPick((field.value = found.name));
    },
    onfocus: () => field.select(),
  });
  return h("span", { class: "champion-field" }, field, h("datalist", { id }, champions.map((c) => h("option", { value: c.name }))));
}

export const loading = (text) => h("p", { class: "waiting", role: "status" }, h("i"), text);
export const store = {
  get: (name, fallback) => JSON.parse(localStorage.getItem(`league-analyst-${name}`) ?? "null") ?? fallback,
  set: (name, value) => localStorage.setItem(`league-analyst-${name}`, JSON.stringify(value)),
};

export function toast(message) {
  document.querySelector(".toast")?.remove();
  const note = h("div", { class: "toast", role: "alert" }, message);
  document.body.append(note);
  move(note, { translate: ["-50% 80px", "-50% 0"] }, { duration: 380, easing: spring(0.18) });
  setTimeout(async () => {
    await note.animate({ opacity: [1, 0], translate: ["-50% 0", "-50% 14px"] }, { duration: calm.matches ? 0 : 130 }).finished.catch(() => {});
    note.remove();
  }, 7000);
}

/** Opens a window out of the button that was pressed. */
export function openBox(box, parts = [...box.children]) {
  document.body.append(box);
  box.showModal();
  box.addEventListener("cancel", (event) => { event.preventDefault(); shut(box); });
  const to = box.getBoundingClientRect(), button = performance.now() - lastPress.at < 900 && lastPress.target?.isConnected && lastPress.target.closest?.("button, a");
  const from = button ? button.getBoundingClientRect() : { left: to.left, top: to.top - 40, width: to.width, height: 0 };
  const [x, y] = [from.left + from.width / 2 - to.left - to.width / 2, from.top + from.height / 2 - to.top - to.height / 2];
  move(box, { opacity: [0, 1] }, { duration: 110 });
  move(box, { translate: [`${x * 0.32}px ${y * 0.32}px`, "0 0"], scale: [0.86, 1] }, { duration: 340, easing: spring(0.1) });
  move(box, { opacity: [0, 1] }, { duration: 170, pseudoElement: "::backdrop" });
  settle(parts, 14);
}

export async function shut(box) {
  if (!calm.matches) {
    box.animate({ opacity: [1, 0] }, { duration: 95, pseudoElement: "::backdrop", fill: "forwards" });
    await box.animate({ opacity: [1, 0], scale: [1, 0.97] }, { duration: 95, fill: "forwards" }).finished.catch(() => {});
  }
  box.close();
}

/** Asks something, and gives back the answer: true or a text, and null for no. */
export function ask(question, { detail, yes = "Yes", field } = {}) {
  return new Promise((resolve) => {
    let answer = null;
    const input = field && h("input", { maxlength: 60, placeholder: field, "aria-label": field, required: true });
    const agree = h("button", { class: "primary" }, yes);
    const box = h(
      "dialog",
      { class: "panel-box ask", "aria-label": question, onclose: () => { box.remove(); resolve(answer); }, onclick: (event) => event.target === box && shut(box) },
      h(
        "form",
        { onsubmit: (event) => { event.preventDefault(); answer = input ? input.value.trim() || null : true; shut(box); } },
        h("h2", {}, question),
        detail && h("p", { class: "soft" }, detail),
        input,
        h("div", { class: "bar-row" }, agree, h("button", { type: "button", onclick: () => shut(box) }, "Cancel")),
      ),
    );
    openBox(box, [...box.firstChild.children]);
    (input ?? agree).focus();
  });
}
