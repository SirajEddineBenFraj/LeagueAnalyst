// Going from page to page. The old page stays until the new one is complete, and then there is one
// movement: what was pressed opens and becomes the new page.

import { h } from "./core.js";
import { calm, inView, lastPress, LEAVE, move, OUT, roll, slideTab, spot, spring } from "./fx.js";

const LINE = 3;
const SHOOT = 140;
const OPEN = 340;
const FRESH = 1500;
const NUMBERS = ".numbers b, .figure b, .versus output, .odds output, .buy output";

const side = document.querySelector(".side");

/** Slow to leave and quick to arrive, so it feels like it has weight. */
const weight = (x) => (x < 0.36 ? 5.096 * x ** 2.35 : 1 - 0.532 * ((1 - x) / 0.64) ** 3.4);

/** Where the new page opens from: the link in the menu, or the card that was pressed. */
function origin(box) {
  const link = side.querySelector(".link.on"), row = link?.getBoundingClientRect(), beside = row && row.right <= box.left + 1;
  const pressed = performance.now() - lastPress.at < FRESH && lastPress.target?.isConnected ? lastPress.target : null;
  if (pressed && !side.contains(pressed) && !pressed.closest("dialog")) {
    const link = pressed.closest("button, a") ?? pressed.closest(".tile"), card = link?.matches(".whole") ? link.closest(".next-match") : link;
    if (card) {
      const { left, top, right, bottom } = card.getBoundingClientRect();
      const start = { left: Math.max(left, box.left), top: Math.max(top, box.top), right: Math.min(right, box.right), bottom: Math.min(bottom, innerHeight) };
      if (start.right > start.left && start.bottom > start.top) return { ...start, card };
    }
  }
  if (beside && row.height) return { left: box.left, right: box.right, top: row.top, bottom: row.bottom, shoots: true };
  const middle = Math.round(innerHeight / 2);
  return { left: box.left, right: box.right, top: middle, bottom: middle + LINE, shoots: true };
}

/** The first things with a surface of their own: tiles, cards, headings. Plain boxes around them don't count. */
function blocks(root, depth = 0) {
  return [...root.children].filter(inView).flatMap((node) => {
    const { display, position, clipPath } = getComputedStyle(node), count = node.children.length;
    if (position === "absolute" || position === "fixed") return [];
    // What has a cut edge moves as one, or its content would slide out from under it.
    const surface = clipPath !== "none" || node.matches(".tile, .card, .banner, header, button, a, h1, h2, p, svg, .art, .board-map, .grid");
    const splits = !surface && depth < 4 && count > 1 && count <= 24 && /grid|flex|block/.test(display);
    return splits ? blocks(node, depth + 1) : [node];
  });
}

/** A picture or a name that is on both pages flies from its old place to its new one. */
function flights(card, next, time) {
  const flown = [];
  for (const before of card?.querySelectorAll("[data-fly]") ?? []) {
    const after = next.querySelector(`[data-fly="${CSS.escape(before.dataset.fly)}"]`);
    if (!after || !inView(after) || after.textContent !== before.textContent) continue;
    const from = before.getBoundingClientRect(), to = after.getBoundingClientRect();
    before.style.visibility = "hidden";
    flown.push(after);
    if (after.matches(".art")) {
      const holder = after.parentElement, inside = { x: to.left - after.offsetLeft, y: to.top - after.offsetTop };
      holder.style.overflow = "visible";
      const flight = move(after, { right: ["auto", "auto"], bottom: ["auto", "auto"], left: [`${from.left - inside.x}px`, `${after.offsetLeft}px`], top: [`${from.top - inside.y}px`, `${after.offsetTop}px`], width: [`${from.width}px`, `${to.width}px`], height: [`${from.height}px`, `${to.height}px`] }, { duration: time, easing: spring(0.05) });
      (flight?.finished ?? Promise.resolve()).catch(() => {}).finally(() => (holder.style.overflow = ""));
    } else {
      const size = parseFloat(getComputedStyle(before).fontSize) / parseFloat(getComputedStyle(after).fontSize);
      move(after, { transformOrigin: ["0 0", "0 0"], transform: [`translate(${from.left - to.left}px, ${from.top - to.top}px) scale(${size})`, "none"] }, { duration: time, easing: spring(0.08) });
    }
  }
  return flown;
}

/** A trip from one page to the next. Starts at once, and opens when it is told to. */
export function travel(old, next, { near = false } = {}) {
  const box = old.getBoundingClientRect(), top = Math.max(box.top, side.getBoundingClientRect().bottom < innerHeight / 2 ? side.getBoundingClientRect().bottom : 0);
  const area = { left: box.left, right: box.left + old.clientWidth, top, bottom: innerHeight };
  const still = calm.matches || document.hidden;
  const start = origin(area), fixed = [];
  let opened = false, over = false, running = [];

  // The old page keeps its place on the screen, whatever happens to the window around it.
  const scroll = old.scrollTop, scrollWindow = scrollY;
  Object.assign(old.style, { position: "fixed", left: `${box.left}px`, top: `${box.top}px`, width: `${box.width}px`, height: `${box.height}px`, zIndex: 0, pointerEvents: "none" });
  old.scrollTop = scroll;
  old.inert = true;
  // All but invisible, and not hidden: the browser then paints the page before it opens, and not while.
  Object.assign(next.style, { opacity: 0.001, zIndex: 2, pointerEvents: "none" });
  next.inert = true;
  old.after(next);

  const place = (node) => (fixed.push(node), document.body.append(node), node);
  const run = (node, keyframes, options) => {
    const animation = node.animate(keyframes, { fill: "both", ...options });
    running.push(animation);
    return animation;
  };
  const width = area.right - area.left;
  const at = ({ left, right }, y) => `translate(${left}px, ${y}px) scaleX(${(right - left) / width})`;
  let veil, edges = [];
  if (!still && !near) {
    veil = place(h("i", { class: "veil", "aria-hidden": "true", style: `left:${area.left}px;width:${width}px` }));
    run(veil, { opacity: [0, 0.72] }, { duration: 260, easing: OUT });
    edges = [start.top, start.bottom - LINE].map((y) => {
      const edge = place(h("i", { class: "edge", "aria-hidden": "true", style: `width:${width}px;height:${LINE}px` }));
      if (!start.shoots) edge.style.transform = at(start, y);
      return edge;
    });
    if (start.shoots) {
      const bar = place(h("i", { class: "sweep", "aria-hidden": "true", style: `left:${area.left}px;top:${start.top}px;width:${width}px;height:${start.bottom - start.top}px` }));
      run(bar, { transform: ["scaleX(0)", "scaleX(1)"] }, { duration: SHOOT, easing: "cubic-bezier(.3,0,.2,1)" });
      edges.forEach((edge, i) => run(edge, { transform: [at({ left: area.left, right: area.left }, i ? start.bottom - LINE : start.top), at(start, i ? start.bottom - LINE : start.top)] }, { duration: SHOOT, easing: "cubic-bezier(.3,0,.2,1)" }));
    }
  }

  function end() {
    if (over) return;
    over = true;
    for (const animation of running) animation.cancel();
    for (const node of fixed) node.remove();
    if (opened) {
      old.remove();
      next.removeAttribute("style");
      next.inert = false;
      return;
    }
    // Somebody pressed another link first, so the old page comes back to life for that trip.
    next.remove();
    old.removeAttribute("style");
    old.inert = false;
    old.scrollTop = scroll;
    window.scrollTo(0, scrollWindow);
  }

  async function open({ scrollTo = 0 } = {}) {
    if (over) return;
    // From here on this is the page, also when somebody presses another link before it is seen.
    opened = true;
    if (!still) await new Promise((resolve) => requestAnimationFrame(() => requestAnimationFrame(resolve)));
    if (!still && !near && start.shoots) await fixed.at(-1).getAnimations()[0]?.finished.catch(() => {});
    if (over) return;
    next.inert = false;
    next.style.opacity = next.style.pointerEvents = "";
    // On a phone the window scrolls, and everywhere else the page does.
    window.scrollTo(0, scrollTo);
    next.scrollTop = scrollTo;
    if (still) return end();
    if (near) return nearby();

    const room = next.getBoundingClientRect(), samples = 24, bar = start.shoots && fixed.at(-1);
    const step = (i) => {
      const p = weight(i / samples), mix = (a, b) => a + (b - a) * p;
      return { left: mix(start.left, area.left), right: mix(start.right, area.right), top: mix(start.top, area.top), bottom: mix(start.bottom, area.bottom) };
    };
    const steps = Array.from({ length: samples + 1 }, (_, i) => step(i));
    const clip = ({ left, right, top: t, bottom }) => `inset(${(t - room.top).toFixed(1)}px ${(room.right - right).toFixed(1)}px ${(room.bottom - bottom).toFixed(1)}px ${(left - room.left).toFixed(1)}px)`;
    const opening = run(next, { clipPath: steps.map(clip) }, { duration: OPEN, easing: "linear" });
    edges.forEach((edge, i) => run(edge, { transform: steps.map((s) => at(s, i ? s.bottom - LINE : s.top)), opacity: [1, 1, 1, 0] }, { duration: OPEN, easing: "linear" }));
    if (bar) run(bar, { opacity: [1, 0] }, { duration: 60, easing: "linear" });
    run(old, { scale: [1, 0.975] }, { duration: OPEN, easing: OUT });
    const middle = (start.top + start.bottom) / 2, flown = flights(start.card, next, 420);
    blocks(next.firstElementChild ?? next).forEach((node, i) => {
      if (flown.some((each) => node.contains(each))) return;
      const { top: y, bottom } = node.getBoundingClientRect(), away = (y + bottom) / 2 > middle ? 1 : -1;
      move(node, { translate: [`0 ${away * 30}px`, "0 0"] }, { duration: 460, delay: 40 + Math.min(i, 14) * 11, easing: spring() });
    });
    numbers();
    await opening.finished.catch(() => {});
    end();
  }

  /** The same kind of page with something else in it: no big movement, only the content changes. */
  async function nearby() {
    // To the right when the choice that changed is further right, like turning a page.
    const chosen = (root) => [...(root.querySelector(".choices")?.children ?? [])].findIndex((each) => each.matches('[aria-pressed="true"], [aria-selected="true"]'));
    const direction = chosen(next) < chosen(old) ? -1 : 1;
    const leaving = run(old, { opacity: [1, 0], translate: ["0 0", `${direction * -34}px 0`] }, { duration: 100, easing: LEAVE });
    next.style.background = "none";
    for (const bar of next.querySelectorAll(".choices")) {
      const before = old.querySelector(`.choices[aria-label="${CSS.escape(bar.getAttribute("aria-label") ?? "")}"]`);
      const [was, is] = [before, bar].map((each) => each?.querySelector('[aria-pressed="true"], [aria-selected="true"]'));
      if (was && is) slideTab(bar, spot(was), is);
    }
    blocks(next.firstElementChild ?? next).forEach((node, i) => {
      if (node.matches(".choices") || node.querySelector(":scope > .choices")) return;
      const delay = 45 + Math.min(i, 12) * 14;
      move(node, { opacity: [0, 1] }, { duration: 110, delay });
      move(node, { translate: [`${direction * 54}px 0`, "0 0"] }, { duration: 380, delay });
    });
    numbers();
    await leaving.finished.catch(() => {});
    next.style.background = "";
    end();
  }

  function numbers() {
    for (const node of next.querySelectorAll(NUMBERS)) if (inView(node)) roll(node);
  }

  return { open, end };
}
