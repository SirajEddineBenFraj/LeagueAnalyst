// The look and feel: dithered pictures, grain, and how everything moves.
// Everything is drawn here in code, so there are no image files to ship.

const BAYER = [
  0, 32, 8, 40, 2, 34, 10, 42, 48, 16, 56, 24, 50, 18, 58, 26, 12, 44, 4, 36, 14, 46, 6, 38, 60, 28, 52, 20, 62, 30, 54, 22,
  3, 35, 11, 43, 1, 33, 9, 41, 51, 19, 59, 27, 49, 17, 57, 25, 15, 47, 7, 39, 13, 45, 5, 37, 63, 31, 55, 23, 61, 29, 53, 21,
];
const PIXEL = 3;
const WIPE_SOLID = 1500;
const WIPE_EDGE = 96;
const threshold = (x, y) => (BAYER[(y % 8) * 8 + (x % 8)] + 0.5) / 64;
export const calm = matchMedia("(prefers-reduced-motion: reduce)");

function paint(width, height, draw) {
  const canvas = document.createElement("canvas");
  canvas.width = width;
  canvas.height = height;
  draw(canvas.getContext("2d"));
  return `url("${canvas.toDataURL()}")`;
}

/** A strip that is solid at one end and breaks into pixels at the other. */
function strip(height, solid = 0) {
  return paint(8 * PIXEL, solid + height, (context) => {
    context.fillRect(0, 0, 8 * PIXEL, solid);
    for (let y = 0; y < height / PIXEL; y++)
      for (let x = 0; x < 8; x++)
        if (1 - (y * PIXEL) / height > threshold(x, y)) context.fillRect(x * PIXEL, solid + y * PIXEL, PIXEL, PIXEL);
  });
}

/** Like the grain of a print: only visible from close by, and never at the cost of reading. */
const grain = (strength) =>
  paint(180, 180, (context) => {
    for (let y = 0; y < 180; y++)
      for (let x = 0; x < 180; x++) {
        context.fillStyle = `rgba(8, 9, 11, ${(Math.random() * strength).toFixed(2)})`;
        context.fillRect(x, y, 1, 1);
      }
  });

const look = document.documentElement.style;
look.setProperty("--melt", strip(48));
look.setProperty("--melt-long", strip(120));
look.setProperty("--wipe", strip(WIPE_EDGE, WIPE_SOLID));
look.setProperty("--grain", grain(0.3));

export const OUT = "cubic-bezier(.16,1,.3,1)";
export const LEAVE = "cubic-bezier(.4,0,1,1)";
/** While a page is being built behind the old one, nothing in it moves. */
export const stage = { building: false };
// A page nobody is looking at doesn't animate, and would stay half shown.
const still = () => calm.matches || document.hidden || stage.building;

const springs = new Map();
/** Quick to answer, with as much bounce as asked. */
export function spring(bounce = 0.12) {
  if (!springs.has(bounce)) {
    const damping = 1 - bounce, speed = 2 * Math.PI * 1.15, wave = speed * Math.sqrt(Math.max(0.0001, 1 - damping * damping));
    const at = (x) => 1 - Math.exp(-damping * speed * x) * (Math.cos(wave * x) + ((damping * speed) / wave) * Math.sin(wave * x));
    springs.set(bounce, `linear(${Array.from({ length: 33 }, (_, i) => (i === 32 ? 1 : at(i / 32).toFixed(4))).join(",")})`);
  }
  return springs.get(bounce);
}

/** Every movement in the app goes through here. Gives back the animation, or null when nothing moves. */
export function move(node, keyframes, options) {
  if (!node || still()) return null;
  return node.animate(keyframes, { duration: 300, easing: OUT, fill: "backwards", ...options });
}

/** Runs something on every frame for a while, with a number that goes from 0 to 1. */
export function each(time, draw) {
  if (still()) return void draw(1);
  const start = document.timeline.currentTime;
  const step = () => {
    const share = Math.min(1, (document.timeline.currentTime - start) / time);
    draw(share);
    if (share < 1) requestAnimationFrame(step);
  };
  draw(0);
  requestAnimationFrame(step);
}

/** Lets something open downwards, like a page does. */
export function reveal(node, { delay = 0, duration = 280 } = {}) {
  move(node, { clipPath: ["inset(0 0 100% 0)", "inset(0 0 0 0)"] }, { duration, delay });
}

/** Lets a list settle into place, almost at once, with the first ones slightly ahead. */
export function settle(nodes, gap = 12) {
  [...nodes].forEach((node, i) => {
    const delay = Math.min(i * gap, 150);
    move(node, { opacity: [0, 1] }, { duration: 110, delay });
    move(node, { translate: ["0 16px", "0 0"] }, { duration: 340, delay });
  });
}

/** Changes what is inside something: the old part leaves to one side, and the new one follows from the other. */
export function exchange(host, nodes, { side = 1, parts = () => [...host.children], gap = 14 } = {}) {
  const old = [...host.childNodes];
  if (still() || !old.length || host.querySelector("iframe, video")) return void host.replaceChildren(...nodes);
  const ghost = document.createElement("div"), box = host.getBoundingClientRect();
  ghost.className = `${host.className} leaving`;
  ghost.setAttribute("aria-hidden", "true");
  ghost.style.cssText = `left:${box.left}px;top:${box.top}px;width:${box.width}px;height:${box.height}px`;
  ghost.append(...old);
  host.replaceChildren(...nodes);
  host.after(ghost);
  ghost.animate({ opacity: [1, 0], translate: ["0 0", `${side * -34}px 0`] }, { duration: 95, easing: LEAVE, fill: "forwards" }).finished.finally(() => ghost.remove());
  parts().filter(inView).forEach((node, i) => {
    const delay = 50 + Math.min(i * gap, 170);
    move(node, { opacity: [0, 1] }, { duration: 100, delay });
    move(node, { translate: [`${side * 52}px 0`, "0 0"] }, { duration: 360, delay });
  });
}

/** Where something is inside its parent: left, top, right, bottom. */
export const spot = (node) => node && [node.offsetLeft, node.offsetTop, node.offsetLeft + node.offsetWidth, node.offsetTop + node.offsetHeight];

/** The white block behind a choice travels to the next one. Its front edge arrives first. */
export function slideTab(bar, from, to, time = 280) {
  if (!from || !to || still()) return;
  const [a, b] = [from, spot(to)], block = document.createElement("i");
  block.className = "tab";
  block.setAttribute("aria-hidden", "true");
  bar.querySelector(":scope > .tab")?.remove();
  bar.classList.add("sliding");
  bar.append(block);
  const lead = (p) => 1 - (1 - Math.min(1, p / 0.55)) ** 3, tail = (p) => 1 - (1 - Math.max(0, (p - 0.13) / 0.87)) ** 3;
  const edge = (k, forward, p) => a[k] + (b[k] - a[k]) * (forward ? lead(p) : tail(p));
  const frames = Array.from({ length: 21 }, (_, i) => {
    const p = i / 20, [left, top] = [0, 1].map((k) => edge(k, b[k] < a[k], p)), [right, bottom] = [2, 3].map((k) => edge(k, b[k] > a[k], p));
    return { left: `${left}px`, top: `${top}px`, width: `${right - left}px`, height: `${bottom - top}px` };
  });
  block.animate(frames, { duration: time, fill: "both" }).finished.catch(() => {}).finally(() => {
    block.remove();
    if (!bar.querySelector(":scope > .tab")) bar.classList.remove("sliding");
  });
}

export function inView(node) {
  const { width, top, bottom } = node.getBoundingClientRect();
  return width > 0 && top < innerHeight && bottom > 0;
}

/** Every press answers in the same frame, before anything has loaded. */
export const lastPress = { at: -1e9, target: null };
addEventListener("pointerdown", (event) => {
  Object.assign(lastPress, { at: performance.now(), target: event.target });
  const target = event.target.closest?.("button, a, [role=button], .press");
  if (!target || target.disabled || calm.matches) return;
  target.animate({ scale: [1, 0.96, 1.008, 1], filter: ["brightness(1)", "brightness(1.45)", "brightness(1.1)", "brightness(1)"] }, { duration: 220, easing: "ease-out" });
}, true);

/** Counts from the number that is shown to a new one. */
export function count(node, to, format = (value) => String(Math.round(value))) {
  const from = node.shown ?? to;
  node.shown = to;
  cancelAnimationFrame(node.counting);
  if (still() || from === to) return void (node.textContent = format(to));
  const start = performance.now();
  const step = (time) => {
    const share = Math.min(1, (time - start) / 330);
    node.textContent = format(from + (to - from) * (1 - (1 - share) ** 3));
    if (share < 1) node.counting = requestAnimationFrame(step);
  };
  node.counting = requestAnimationFrame(step);
}

/** A number that is already on the page counts up to itself. Records like 9–11 stay as they are. */
export function roll(node, time = 540) {
  const text = node.textContent, found = text.match(/-?\d[\d,]*(\.\d+)?/);
  if (!found || node.children.length || /\d\s*[–:]\s*\d/.test(text)) return;
  const to = Number(found[0].replace(/,/g, "")), digits = found[1] ? found[1].length - 1 : 0, commas = found[0].includes(",");
  const write = (value) => value.toFixed(digits).replace(commas ? /\B(?=(\d{3})+(?!\d))/g : /$^/, ",");
  each(time, (share) => (node.textContent = share === 1 ? text : text.replace(found[0], write(to * (1 - (1 - share) ** 4)))));
}

const pictures = new Map();
/** Pictures that are still on their way. */
export const arriving = new Set();
function load(source) {
  if (!pictures.has(source))
    pictures.set(
      source,
      new Promise((resolve, reject) => {
        const image = new Image();
        image.crossOrigin = "anonymous";
        image.onload = () => resolve(image);
        image.onerror = reject;
        image.src = source;
      }),
    );
  const picture = pictures.get(source);
  arriving.add(picture);
  picture.catch(() => {}).finally(() => arriving.delete(picture));
  return picture;
}

/** Draws a picture with one colour of ink, as square pixels. */
export async function dither(canvas, source, ink, { width = 110, height = 78, focus = 0.12, zoom = 1 } = {}) {
  const image = await load(source).catch(() => null);
  if (!image) return;
  canvas.width = width;
  canvas.height = height;
  const context = canvas.getContext("2d", { willReadFrequently: true });
  const scale = Math.max(width / image.width, height / image.height) * zoom;
  const [w, h] = [image.width * scale, image.height * scale];
  const lightness = (blur) => {
    context.filter = blur ? `blur(${blur}px)` : "none";
    context.drawImage(image, (width - w) / 2, (height - h) * focus, w, h);
    const { data } = context.getImageData(0, 0, width, height);
    return Float32Array.from({ length: width * height }, (_, i) => (data[i * 4] * 0.3 + data[i * 4 + 1] * 0.59 + data[i * 4 + 2] * 0.11) / 255);
  };
  // With one colour, faces only show if small differences count for more than large bright areas.
  const around = lightness(Math.round(width / 9));
  const light = lightness(0).map((value, i) => value * 0.5 + (value - around[i]) * 1.5);
  const picture = context.createImageData(width, height);
  // A few very dark or bright spots must not wash out the rest.
  const sorted = light.slice().sort();
  const [low, high] = [sorted[Math.floor(sorted.length * 0.04)], sorted[Math.floor(sorted.length * 0.97)]];
  for (let i = 0; i < light.length; i++) {
    const value = Math.min(1, Math.max(0, (light[i] - low) / (high - low || 1)));
    const on = value > threshold(i % width, Math.floor(i / width));
    picture.data.set([ink[0], ink[1], ink[2], on ? 255 : 0], i * 4);
  }
  context.putImageData(picture, 0, 0);
}
