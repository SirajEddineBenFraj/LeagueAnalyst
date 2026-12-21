// Your own tier lists. Drag things into tiers, or press one and then a tier.

import { api, ask, championField, championIcon, choices, h, itemIcon, loading, ROLES, roleIcon, store, title, toast } from "./core.js";
import { calm } from "./fx.js";
import { loadItems } from "./plan.js";

const COLOURS = ["#ff7285", "#ffa45e", "#ffd36b", "#86dcab", "#74b6ff", "#ad9bff", "#ff9ed0", "#9aa3b2"];
const KINDS = [["champions", "Champions"], ["items", "Items"], ["duos", "Duos"]];
const SOURCES = { champions: [["ranked", "ranked play"], ["pro", "pro play"]], items: [["items", "pro games"]], duos: [["duos", "pro play"]] };
const DRAG_AFTER = 5;
const keyOf = (entry) => entry.join("+");
const newId = () => `list-${Date.now().toString(36)}`;
const blank = (kind = "champions") => ({ name: "My tier list", kind, rows: ["S", "A", "B", "C", "D"].map((name) => ({ name, entries: [] })) });

export function makerView(state) {
  let id = store.get("tier-list", newId()), list = blank(), saved = {}, items = {}, saving;
  let role = null, search = "", picked = null, duos = [], extra = [];
  const node = h("div", { class: "maker" }, loading("Opening your lists"));

  const placed = () => new Set(list.rows.flatMap((row) => row.entries.map(keyOf)));

  function save() {
    store.set("tier-list", id);
    clearTimeout(saving);
    saving = setTimeout(async () => {
      saved[id] = (await api(`tierlists/${id}`, { method: "PUT", json: list })).saved;
    }, 400);
  }

  /** Runs a change, and lets everything that moved glide to its new place. */
  function change(action) {
    const before = new Map([...node.querySelectorAll(".chip")].map((chip) => [chip.dataset.key, chip.getBoundingClientRect()]));
    action();
    draw();
    save();
    if (calm.matches || document.hidden) return;
    for (const chip of node.querySelectorAll(".chip")) {
      const old = before.get(chip.dataset.key);
      if (!old) continue;
      const now = chip.getBoundingClientRect();
      const [x, y] = [old.left - now.left, old.top - now.top];
      if (x || y) chip.animate({ translate: [`${x}px ${y}px`, "0 0"] }, { duration: 190, easing: "cubic-bezier(.16,1,.3,1)" });
    }
  }

  /** `row` is a number, or null for the pool. */
  function place(entry, row, index = Infinity) {
    const key = keyOf(entry);
    change(() => {
      const from = list.rows.findIndex((r) => r.entries.some((e) => keyOf(e) === key));
      const at = from >= 0 ? list.rows[from].entries.findIndex((e) => keyOf(e) === key) : -1;
      if (from >= 0) list.rows[from].entries.splice(at, 1);
      // Taking it out moved everything after it one place forward.
      if (row !== null) list.rows[row].entries.splice(from === row && at < index ? index - 1 : index, 0, entry);
      picked = null;
    });
  }

  function picture(name) {
    if (list.kind !== "items") return championIcon(name, { draggable: "false" });
    const number = Object.keys(items).find((n) => items[n].name === name);
    return h("img", { src: itemIcon(number), alt: name, title: name, loading: "lazy", draggable: "false" });
  }

  function chip(entry) {
    const key = keyOf(entry);
    const found = h("button", { class: "chip", "data-key": key, "aria-pressed": String(picked && keyOf(picked) === key), "aria-label": entry.join(" and "), title: entry.join(" and ") }, entry.map(picture));
    found.onclick = () => {
      if (found.dragged) return;
      picked = picked && keyOf(picked) === key ? null : entry;
      for (const each of node.querySelectorAll(".chip")) each.setAttribute("aria-pressed", String(Boolean(picked) && each.dataset.key === keyOf(picked)));
      node.classList.toggle("placing", Boolean(picked));
    };
    found.onkeydown = (event) => {
      const row = Number(event.key) - 1;
      if (row >= 0 && row < list.rows.length) place(entry, row);
      else if (event.key === "Delete" || event.key === "Backspace") place(entry, null);
      else return;
      event.preventDefault();
      node.querySelector(`.chip[data-key="${CSS.escape(key)}"]`)?.focus();
    };
    found.onpointerdown = (event) => event.button === 0 && drag(event, found, entry);
    return found;
  }

  function drag(event, source, entry) {
    const [fromX, fromY] = [event.clientX, event.clientY];
    const marker = h("i", { class: "marker" });
    let ghost = null, target = null;

    function move(now) {
      if (!ghost) {
        if (Math.hypot(now.clientX - fromX, now.clientY - fromY) < DRAG_AFTER) return;
        ghost = source.cloneNode(true);
        ghost.classList.add("ghost");
        document.body.append(ghost);
        source.classList.add("lifted");
        source.dragged = true;
      }
      ghost.style.translate = `${now.clientX}px ${now.clientY}px`;
      const zone = document.elementFromPoint(now.clientX, now.clientY)?.closest("[data-zone]");
      target = null;
      marker.remove();
      if (!zone) return;
      if (zone.dataset.zone === "pool") return void (target = { row: null });
      const chips = [...zone.querySelectorAll(".chip")];
      const index = chips.findIndex((each) => {
        const box = each.getBoundingClientRect();
        return now.clientY < box.bottom && (now.clientY < box.top || now.clientX < box.left + box.width / 2);
      });
      target = { row: Number(zone.dataset.zone), index: index < 0 ? chips.length : index };
      zone.insertBefore(marker, chips[index] ?? null);
    }

    function end(cancelled) {
      removeEventListener("pointermove", move);
      removeEventListener("pointerup", drop);
      removeEventListener("pointercancel", stop);
      marker.remove();
      ghost?.remove();
      source.classList.remove("lifted");
      setTimeout(() => (source.dragged = false));
      if (ghost && target && !cancelled) place(entry, target.row, target.index);
    }
    const drop = () => end(false);
    const stop = () => end(true);
    addEventListener("pointermove", move);
    addEventListener("pointerup", drop);
    addEventListener("pointercancel", stop);
  }

  function pool() {
    const used = placed();
    const words = search.trim().toLowerCase();
    const all = {
      champions: () => state.champions.filter((c) => !role || c.roles.slice(0, 2).includes(role)).map((c) => [c.name]),
      items: () => [...new Set(Object.values(items).filter((item) => item.finished || item.boots).map((item) => item.name))].sort().map((name) => [name]),
      duos: () => [...extra, ...duos.filter((d) => !role || d.role === role || d.partnerRole === role).map((d) => d.names)],
    }[list.kind]();
    const seen = new Set();
    return all.filter((entry) => {
      const key = keyOf(entry);
      if (used.has(key) || seen.has(key) || !entry.some((name) => name.toLowerCase().includes(words))) return false;
      return seen.add(key);
    });
  }

  function row(tier, index) {
    const swap = (other) => change(() => ([list.rows[index], list.rows[other]] = [list.rows[other], list.rows[index]]));
    return h(
      "section",
      { class: "own-tier", style: `--tier:${COLOURS[index % COLOURS.length]}`, "aria-label": `Tier ${tier.name}` },
      h("div", { class: "own-label", onclick: () => picked && place(picked, index) }, h("input", { value: tier.name, "aria-label": "Name of this tier", maxlength: 60, onclick: (event) => picked && event.target.blur(), onchange: (event) => { tier.name = event.target.value.trim() || tier.name; draw(); save(); } })),
      h("div", { class: "own-entries", "data-zone": String(index), onclick: (event) => event.target === event.currentTarget && picked && place(picked, index) }, tier.entries.map(chip)),
      h(
        "div",
        { class: "own-tools" },
        h("button", { title: "Move up", "aria-label": `Move ${tier.name} up`, disabled: index === 0, onclick: () => swap(index - 1) }, "↑"),
        h("button", { title: "Move down", "aria-label": `Move ${tier.name} down`, disabled: index === list.rows.length - 1, onclick: () => swap(index + 1) }, "↓"),
        h("button", { title: "Remove this tier", "aria-label": `Remove ${tier.name}`, disabled: list.rows.length === 1, onclick: () => change(() => list.rows.splice(index, 1)) }, "×"),
      ),
    );
  }

  function draw() {
    const waiting = pool();
    const others = Object.entries(saved).filter(([key]) => key !== id);
    const poolBox = h("div", { class: "own-pool", "data-zone": "pool" }, waiting.map(chip));
    const refill = () => {
      poolBox.replaceChildren(...pool().map(chip));
    };
    node.classList.remove("placing");
    node.replaceChildren(
      h(
        "div",
        { class: "bar-row" },
        h("input", { class: "plan-name", value: list.name, "aria-label": "Name of this list", maxlength: 60, onchange: (event) => { list.name = event.target.value.trim() || "My tier list"; save(); } }),
        h(
          "select",
          { "aria-label": "Saved lists", onchange: (event) => open(event.target.value) },
          h("option", { value: "" }, "Your lists"),
          h("option", { value: "new" }, "Start a new list"),
          h("option", { value: "copy" }, "Duplicate this list"),
          others.length > 0 && h("option", { value: "delete" }, "Delete this list"),
          others.map(([key, other]) => h("option", { value: `open:${key}` }, other.name)),
        ),
        choices("What to rank", KINDS, list.kind, async (kind) => {
          if (placed().size && !(await ask("Start this list again?", { detail: "This empties the tiers.", yes: "Empty them" }))) return draw();
          [role, search, extra] = [null, "", []];
          change(() => (list = { ...blank(kind), name: list.name }));
        }),
        SOURCES[list.kind].map(([source, label]) => h("button", { onclick: () => fill(source, label) }, `Fill from ${label}`)),
      ),
      h("div", { class: "own-rows" }, list.rows.map(row)),
      h("div", { class: "bar-row" }, h("button", { disabled: list.rows.length >= 12, onclick: () => change(() => list.rows.push({ name: "New tier", entries: [] })) }, "Add a tier"), h("span", { class: "soft" }, "Drag things into a tier. Or press one, then a tier. With the keyboard, the numbers 1 to 9 pick the tier.")),
      h(
        "div",
        { class: "bar-row" },
        h("input", { type: "search", value: search, placeholder: `Search ${list.kind}`, "aria-label": `Search ${list.kind}`, oninput: (event) => { search = event.target.value; refill(); } }),
        list.kind !== "items" && choices("Role", [[null, "All"], ...ROLES.map((r) => [r, roleIcon(r)])], role, (next) => { role = next; refill(); }),
        list.kind === "duos" && duoMaker(),
      ),
      poolBox,
    );
  }

  function duoMaker() {
    const pair = [null, null];
    const add = h("button", { onclick: () => {
      if (!pair[0] || !pair[1] || pair[0] === pair[1]) return toast("Choose two different champions");
      extra.unshift([...pair]);
      draw();
    } }, "Add this duo");
    return h("span", { class: "bar-row" }, [0, 1].map((i) => championField(i ? "Second champion" : "First champion", state.champions, "", (name) => (pair[i] = name))), add);
  }

  /** The app's own numbers as a starting point. */
  async function fill(source, label) {
    if (placed().size && !(await ask(`Fill the tiers from ${label}?`, { detail: "This replaces what is in them.", yes: "Replace" }))) return;
    const { tiers } = await api(`tiers/${source}`);
    const wanted = role ? tiers.filter((entry) => entry.role === role || entry.partnerRole === role) : tiers;
    if (!role && list.kind !== "duos") toast("This mixes every role. Choose a role below first to fill just that one");
    change(() => {
      const seen = new Set();
      list.rows = ["S", "A", "B", "C", "D"].map((name) => ({
        name,
        entries: wanted.filter((entry) => entry.tier === name && !seen.has(keyOf(entry.names)) && seen.add(keyOf(entry.names))).map((entry) => entry.names),
      }));
    });
  }

  async function open(choice) {
    if (choice === "new") [id, list] = [newId(), blank(list.kind)];
    else if (choice === "copy") {
      [id, list] = [newId(), { ...structuredClone(list), name: `${list.name}, copy`.slice(0, 60) }];
      toast("This is the copy. The original is saved");
    } else if (choice === "delete") {
      if (!(await ask(`Delete “${list.name}”?`, { detail: "This can't be undone.", yes: "Delete it" }))) return draw();
      clearTimeout(saving);
      await api(`tierlists/${id}`, { method: "DELETE" });
      delete saved[id];
      [id, list] = Object.entries(saved)[0];
    } else if (choice.startsWith("open:")) {
      id = choice.slice(5);
      list = structuredClone(saved[id]);
    } else return;
    [picked, extra] = [null, []];
    draw();
    save();
  }

  Promise.all([api("tierlists"), loadItems(), api("tiers/duos").catch(() => ({ tiers: [] }))])
    .then(([lists, known, pairs]) => {
      [saved, items, duos] = [lists.tierlists, known, pairs.tiers];
      if (saved[id]) list = structuredClone(saved[id]);
      draw();
    })
    .catch((error) => node.replaceChildren(h("p", { class: "hint" }, `${title(error.message)}`)));
  return node;
}
