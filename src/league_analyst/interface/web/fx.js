// The look and feel: dithered pictures, pixel wipes, grain, press flashes and counting numbers.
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

/** Lets something appear from the top, with an edge of pixels. */
export function reveal(node, { delay = 0, duration = 300 } = {}) {
  // A page nobody is looking at doesn't animate, and would stay half shown.
  if (calm.matches || document.hidden) return;
  const height = node.offsetHeight || 400;
  node.style.maskImage = node.style.webkitMaskImage = "var(--wipe)";
  node.style.maskRepeat = "repeat-x";
  const run = node.animate(
    { maskPosition: [`0 ${-WIPE_SOLID - WIPE_EDGE}px`, `0 ${height - WIPE_SOLID}px`] },
    { duration, delay, easing: "steps(16)", fill: "both" },
  );
  setTimeout(() => {
    run.cancel();
    node.style.maskImage = node.style.webkitMaskImage = node.style.maskRepeat = "";
  }, delay + duration + 40);
}

/** Lets a list settle into place, almost at once, with the first ones slightly ahead. */
export function settle(nodes, gap = 12) {
  if (calm.matches || document.hidden) return;
  [...nodes].forEach((node, index) =>
    node.animate(
      { opacity: [0, 1], translate: ["0 7px", "0 0"] },
      { duration: 210, delay: Math.min(index * gap, 160), easing: "cubic-bezier(.16,1,.3,1)", fill: "backwards" },
    ),
  );
}

/** Every press answers in the same frame, before anything has loaded. */
addEventListener("pointerdown", (event) => {
  const target = event.target.closest?.("button, a, [role=button], .press");
  if (!target || target.disabled || calm.matches) return;
  target.animate({ filter: ["brightness(2.4) contrast(.7)", "none"] }, { duration: 170, easing: "ease-out" });
  target.animate({ scale: [0.975, 1] }, { duration: 200, easing: "cubic-bezier(.16,1,.3,1)" });
});

/** Counts from the number that is shown to a new one. */
export function count(node, to, format = (value) => String(Math.round(value))) {
  const from = node.shown ?? to;
  node.shown = to;
  cancelAnimationFrame(node.counting);
  if (calm.matches || document.hidden || from === to) return void (node.textContent = format(to));
  const start = performance.now();
  const step = (time) => {
    const share = Math.min(1, (time - start) / 330);
    node.textContent = format(from + (to - from) * (1 - (1 - share) ** 3));
    if (share < 1) node.counting = requestAnimationFrame(step);
  };
  node.counting = requestAnimationFrame(step);
}

const pictures = new Map();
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
  return pictures.get(source);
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
