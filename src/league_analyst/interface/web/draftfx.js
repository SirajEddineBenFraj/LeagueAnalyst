// What a pick and a ban feel like: the champion flies to its place, hits it, and the odds follow.

import { h } from "./core.js";
import { calm, each, inView, LEAVE, move, OUT, spring } from "./fx.js";

const FLIGHT = 170;
const $ = (selector, root) => root.querySelector(selector);
const all = (selector, root) => [...root.querySelectorAll(selector)];
const middle = ({ left, top, width, height }) => [left + width / 2, top + height / 2];
const fixed = (node, { left, top, width, height }, layer) => Object.assign(node.style, { position: "fixed", zIndex: layer, margin: 0, pointerEvents: "none", left: `${left}px`, top: `${top}px`, width: `${width}px`, height: `${height}px` });
const gone = (animation, node) => animation.finished.catch(() => {}).finally(() => node.remove());

/** A copy that looks the same, with what was painted on its canvases. */
function twin(node) {
  const copy = node.cloneNode(true), painted = all("canvas", node);
  all("canvas", copy).forEach((canvas, i) => painted[i].width && canvas.getContext("2d").drawImage(painted[i], 0, 0));
  copy.setAttribute("aria-hidden", "true");
  return copy;
}

const chances = (board) => all(".banner .score b", board).map((b) => parseFloat(b.textContent));

/** The odds roll to their new value, and lean towards whoever gained. */
export function odds(board, before, delay = 0) {
  const numbers = all(".banner .score b", board), after = chances(board);
  if (before.length !== 2 || Math.abs(after[0] - before[0]) < 0.05) return;
  const up = after[0] > before[0], show = (b, value) => {
    const [whole, decimal] = value.toFixed(1).split(".");
    b.firstChild.textContent = whole;
    b.lastChild.textContent = `.${decimal}`;
  };
  numbers.forEach((b, i) => show(b, before[i]));
  setTimeout(() => each(430, (share) => numbers.forEach((b, i) => show(b, before[i] + (after[i] - before[i]) * (1 - (1 - share) ** 3)))), delay);
  move(numbers[up ? 0 : 1], { scale: [1, 1.12, 1] }, { duration: 420, delay, easing: "ease-out" });
  move(numbers[up ? 1 : 0], { scale: [1, 0.95, 1], opacity: [1, 0.6, 1] }, { duration: 420, delay, easing: "ease-out" });
  const beam = h("i", { class: `beam ${up ? "blue" : "red"}`, "aria-hidden": "true" });
  $(".banner", board).append(beam);
  const sweep = move(beam, { opacity: [0, 1, 1, 0], left: up ? ["46%", "22%", "-2%", "-26%"] : ["28%", "53%", "79%", "104%"] }, { duration: 460, delay });
  if (sweep) gone(sweep, beam);
  else beam.remove();
  const step = all(".steps path", board).at(-1);
  if (step) {
    const length = step.getTotalLength();
    move(step, { strokeDasharray: [`${length} ${length}`, `${length} ${length}`], strokeDashoffset: [length, 0] }, { duration: 320, delay: delay + 60 });
  }
}

/** Takes a champion off the list, the moment it is pressed. Tell it to `land` once the draft knows where. */
export function takeOff(board, panel, image) {
  if (calm.matches || document.hidden || !image?.isConnected || !inView(image)) return null;
  const from = image.getBoundingClientRect(), before = chances(board), waiting = $(".card.active", board)?.getBoundingClientRect(), banning = Boolean($(".bans .next", board));
  const flyer = image.cloneNode();
  flyer.className = "flyer";
  fixed(flyer, from, 40);
  // The old list leaves while the champion flies, so the panel is never empty.
  const leaving = [".turn", ".suggestions"].flatMap((name) => {
    const node = $(name, panel);
    if (!node) return [];
    const copy = twin(node);
    fixed(copy, node.getBoundingClientRect(), 30);
    copy.style.height = "";
    if (name === ".suggestions") [...node.children].forEach((line, i) => line.contains(image) && (copy.children[i].style.visibility = "hidden"));
    return [copy];
  });
  document.body.append(flyer);
  // It answers before the server does.
  flyer.animate({ scale: [1, 1.22] }, { duration: 110, easing: OUT, fill: "forwards" });

  function fly(target) {
    const to = target.getBoundingClientRect(), [a, b] = [middle(from), middle(to)], size = Math.min(to.width, to.height) / from.width, lift = Math.min(90, Math.abs(b[0] - a[0]) * 0.1);
    const path = Array.from({ length: 13 }, (_, i) => {
      const p = i / 12, e = p ** 1.9;
      return { transform: `translate(${(b[0] - a[0]) * e}px, ${(b[1] - a[1]) * e - Math.sin(p * Math.PI) * lift}px) scale(${1 + (size / 1.22 - 1) * e}) rotate(${-7 * Math.sin(p * Math.PI)}deg)` };
    });
    gone(flyer.animate(path, { duration: FLIGHT, fill: "forwards" }), flyer);
  }

  function lamp(host, inside = host) {
    const light = h("i", { class: "flash", "aria-hidden": "true" });
    inside.append(light);
    gone(light.animate({ opacity: [1, 0] }, { duration: 220, delay: FLIGHT, easing: "ease-out", fill: "both" }), light);
    return light;
  }

  function panelIn(delay) {
    document.body.append(...leaving);
    for (const copy of leaving) {
      if (copy.matches(".turn")) gone(copy.animate({ opacity: [1, 0] }, { duration: 90, delay: 60, fill: "both" }), copy);
      else {
        const lines = [...copy.children].map((line, i) => line.animate({ opacity: [1, 0], translate: ["0 0", "-26px 0"] }, { duration: 110, delay: 20 + 12 * i, easing: LEAVE, fill: "both" }));
        Promise.allSettled(lines.map((line) => line.finished)).then(() => copy.remove());
      }
    }
    move($(".turn h1", panel), { clipPath: ["inset(0 0 100% 0)", "inset(0 0 -20% 0)"], translate: ["0 .6em", "0 0"] }, { duration: 300, delay });
    all(".suggestions li", panel).forEach((line, i) => {
      move(line, { opacity: [0, 1] }, { duration: 110, delay: delay + i * 20 });
      move(line, { translate: ["34px 0", "0 0"] }, { duration: 320, delay: delay + i * 20 });
    });
  }

  /** The place that is next lights up from below. */
  function arm(delay) {
    move($(".card.active", board), { clipPath: ["inset(100% 0 0 0)", "inset(0)"] }, { duration: 260, delay });
    move($(".bans .next", board), { scale: [0, 1.25, 1] }, { duration: 260, delay, easing: "ease-out" });
  }

  function landBan(image_) {
    const box = image_.parentElement;
    fly(box);
    image_.animate({ opacity: [0, 0] }, { duration: FLIGHT });
    move(image_, { scale: [1.9, 0.9, 1], rotate: ["-10deg", "3deg", "0deg"], filter: ["grayscale(0) brightness(1.6) contrast(1)", "grayscale(1) brightness(.9) contrast(1.2)", "grayscale(1) brightness(.7) contrast(1.2)"] }, { duration: 300, delay: FLIGHT, easing: "ease-out", fill: "none" });
    lamp(box);
    const slash = h("i", { class: "slash", "aria-hidden": "true" });
    box.append(slash);
    gone(slash.animate({ scale: ["0 1", "1 1", "1 1"], opacity: [1, 1, 0] }, { duration: 420, delay: FLIGHT + 40, easing: OUT, fill: "both" }), slash);
    move(box.parentElement, { translate: ["0 0", "0 5px", "0 -2px", "0 0"] }, { duration: 220, delay: FLIGHT, easing: "ease-out" });
  }

  function landPick(card) {
    const picture = $(".art", card), colour = $(".colour", picture), label = $(".label", card), row = card.parentElement, others = all(".card", row), at = others.indexOf(card);
    fly(card);
    for (const node of [picture, label, $(".number", card)]) node?.animate({ opacity: [0, 0] }, { duration: FLIGHT });
    // It lands in full colour, too large and too bright, and then takes the colour of its team.
    move(picture, { scale: [1.42, 1] }, { duration: 430, delay: FLIGHT, easing: spring(0.18), fill: "none" });
    const light = lamp(card);
    if (waiting) {
      // The light glides from the place that was waiting to the one the champion takes.
      const goal = card.getBoundingClientRect(), home = row.getBoundingClientRect(), glow = h("i", { class: "glow", "aria-hidden": "true", style: `left:${waiting.left - home.left}px;top:${waiting.top - home.top}px;width:${waiting.width}px;height:${waiting.height}px` });
      row.append(glow);
      gone(glow.animate({ translate: ["0 0", `${goal.left - waiting.left}px ${goal.top - waiting.top}px`] }, { duration: FLIGHT, easing: "cubic-bezier(.5,0,.2,1)", fill: "both" }), glow);
      light.animate({ opacity: [0, 0] }, { duration: FLIGHT });
    }
    move(card, { translate: ["0 0", `0 ${card.matches(".blue") ? 9 : -9}px`, "0 -2px", "0 0"] }, { duration: 300, delay: FLIGHT, easing: "ease-out" });
    others.forEach((other, i) => i !== at && move(other, { translate: ["0 0", `${Math.sign(i - at) * (10 - 2 * Math.abs(i - at))}px 0`, "0 0"] }, { duration: 330, delay: FLIGHT + 12 * Math.abs(i - at), easing: "ease-out" }));
    const drain = Array.from({ length: 19 }, (_, i) => ({ maskPosition: `0 ${-900 - (700 * i) / 18}px`, easing: "steps(1)" }));
    colour.animate([{ maskPosition: "0 -900px" }, { maskPosition: "0 -900px" }], { duration: FLIGHT + 420 });
    colour.animate(drain, { duration: 400, delay: FLIGHT + 420 });
    move($("strong", label), { translate: ["0 1.1em", "0 0"], opacity: [0, 1] }, { duration: 280, delay: FLIGHT + 60 });
    move($("b", label), { scale: [0, 1.4, 1] }, { duration: 300, delay: FLIGHT + 190, easing: "ease-out" });
  }

  return {
    land(champion) {
      const target = $(banning ? `.bans img[alt="${CSS.escape(champion)}"]` : `.card[data-champion="${CSS.escape(champion)}"]`, board);
      if (!target) return flyer.remove();
      if (banning) landBan(target);
      else landPick(target);
      odds(board, before, FLIGHT + 50);
      panelIn(FLIGHT + 70);
      arm(FLIGHT + (banning ? 160 : 240));
    },
    drop: () => flyer.remove(),
  };
}

/** The card that was pressed stretches over the row of the other team and becomes its plan. */
export function unfold(plan, card, old) {
  const box = plan.getBoundingClientRect(), from = card.getBoundingClientRect(), above = from.top < box.top;
  if (old && !calm.matches) {
    fixed(old, box, 1);
    document.body.append(old);
    gone(old.animate({ translate: ["0 0", `0 ${above ? 70 : -70}px`], opacity: [1, 0] }, { duration: 160, easing: LEAVE, fill: "both" }), old);
  }
  const [left, right] = [Math.max(0, from.left - box.left), Math.max(0, box.right - from.right)], shape = (depth) => (above ? `inset(0 ${right}px ${depth}% ${left}px)` : `inset(${depth}% ${right}px 0 ${left}px)`);
  move(plan, { clipPath: [shape(100), shape(62), "inset(0 0 0 0)"], offset: [0, 0.3, 1] }, { duration: 420 });
  move($(".art", plan), { scale: [1.25, 1], translate: ["40px 0", "0 0"] }, { duration: 620 });
  arrive($(".plan-lead", plan), 60);
  arrive($(".plan-links", plan), 100);
}

/** What a plan says comes in one after the other. */
export function arrive(part, delay = 0) {
  [...part.children].forEach((node, i) => {
    move(node, { opacity: [0, 1] }, { duration: 110, delay: delay + i * 13 });
    move(node, { translate: ["0 20px", "0 0"] }, { duration: 320, delay: delay + i * 13 });
  });
  all(".item, .runes img, .skills i", part).forEach((node, i) => move(node, { scale: [0, 1] }, { duration: 280, delay: delay + 40 + i * 9, easing: spring(0.25) }));
}

/** And back: the plan folds into its card, and the row of the other team returns. */
export function fold(plan, card, row) {
  if (calm.matches || document.hidden) return;
  const box = plan.getBoundingClientRect(), from = card?.getBoundingClientRect(), copy = twin(plan);
  if (!from) return;
  return () => {
    fixed(copy, box, 2);
    document.body.append(copy);
    const above = from.top < box.top, [left, right] = [Math.max(0, from.left - box.left), Math.max(0, box.right - from.right)];
    gone(copy.animate({ clipPath: ["inset(0 0 0 0)", above ? `inset(0 ${right}px 100% ${left}px)` : `inset(100% ${right}px 0 ${left}px)`] }, { duration: 220, easing: "cubic-bezier(.5,0,.2,1)", fill: "both" }), copy);
    all(".card", row()).forEach((other, i) => move(other, { translate: [`0 ${above ? 40 : -40}px`, "0 0"] }, { duration: 380, delay: 60 + i * 18, easing: spring() }));
  };
}

export { twin };
