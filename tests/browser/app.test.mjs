// Uses the app like a person: with a mouse, on a computer and on a phone.
// node --test tests/browser/app.test.mjs

import assert from "node:assert/strict";
import { after, afterEach, before, describe, test } from "node:test";
import { openBrowser, startApp, wait } from "./driver.mjs";

const PAGES = { Home: "home", Opponents: "prep", "Draft room": "draft", Playbook: "playbook", "My team": "team", Matchups: "matchup", Builds: "champion", "Tier lists": "tiers", "Pro games": "pro", "My games": "replays", "Fight lab": "fight", Data: "data" };
/** One page, that can be used, with nothing of the last one left. */
const SETTLED = `document.querySelectorAll("main").length === 1 && !document.querySelector(".veil, .edge, .sweep") && !document.querySelector("main").inert && getComputedStyle(document.querySelector("main")).opacity === "1"`;
const picks = `document.querySelectorAll(".card.press").length`, bans = `document.querySelectorAll(".bans img").length`;

let app, browser;
before(async () => ([app, browser] = await Promise.all([startApp(), openBrowser()])));
after(async () => {
  await browser?.close();
  app?.stop();
});
afterEach(() => assert.deepEqual(browser.problems.splice(0), [], "errors in the page"));

const open = async (page) => {
  await browser.go(`${app.address}/?${Math.random()}#/${page}`);
  await browser.see(`document.querySelector("main")?.childElementCount > 0 && ${SETTLED}`, `${page} to open`, 15_000);
};

test("every link opens its page", async () => {
  await open("home");
  for (const [name, address] of Object.entries(PAGES)) {
    await browser.press(".side .link", name);
    await browser.see(`location.hash === "#/${address}" && document.title === "${name}, LeagueAnalyst" && ${SETTLED}`, `${name} to open`);
    assert.doesNotMatch(await browser.run(`return document.querySelector("main").innerText`), /can't be shown/, name);
  }
});

test("pressing another link in the middle of a page change still gets there", async () => {
  await open("home");
  for (const pause of [0, 16, 40, 90, 200, 340]) {
    await browser.run(`location.hash = "#/tiers"; await new Promise((r) => setTimeout(r, ${pause})); location.hash = "#/team"`);
    await browser.see(`document.title.startsWith("My team") && ${SETTLED}`, `the last page, after ${pause} ms`);
    assert.match(await browser.run(`return document.querySelector("main h1").textContent`), /team/i);
    await browser.run(`location.hash = "#/home"`);
    await browser.see(`document.title.startsWith("Home") && ${SETTLED}`);
  }
});

test("going back returns to the same place, also when the page is slow", async () => {
  await open("prep/new/T4");
  const scroll = `document.querySelector("main").scrollTop`;
  await browser.see(`location.hash.startsWith("#/prep/prep-") && document.querySelector("main").scrollHeight > 1500 && ${SETTLED}`);
  await browser.run(`document.querySelector("main").scrollTop = 500`);
  await browser.run(`location.hash = "#/team"`);
  await browser.see(`document.title.startsWith("My team") && ${SETTLED}`);
  // The numbers about the opponent come two seconds later.
  await browser.run(`const ask = window.fetch; window.fetch = async (path, ...rest) => { if (String(path).includes("/scout/")) await new Promise((r) => setTimeout(r, 2000)); return ask(path, ...rest); }; history.back()`);
  await browser.see(`document.title.startsWith("Opponents") && ${SETTLED}`);
  await browser.see(`${scroll} === 500`, "the same place");
});

test("a whole draft, with undo", async () => {
  await open("draft");
  // Two bans and two picks for each role. The invented season has eight champions in each.
  const champions = [7, 6, 1, 2].flatMap((number) => ["top", "jungle", "mid", "bot", "support"].map((role) => `${role}-${number}`));
  const order = [...champions.slice(0, 6), ...champions.slice(10, 16), ...champions.slice(6, 10), ...champions.slice(16)];
  for (const [i, champion] of order.entries()) {
    await browser.press(`.grid button[aria-label="${champion}"]`);
    await browser.see(`${picks} + ${bans} === ${i + 1}`, `${champion} on the board`);
  }
  assert.match(await browser.run(`return document.querySelector(".turn").textContent`), /Draft complete/);
  await browser.press(".panel footer button", "Undo");
  await browser.see(`${picks} === 9`);
});

test("the guesses about the other team can be shown and picked", async () => {
  await open("draft");
  await browser.press(".panel footer button", "Restart");
  await browser.see(`${bans} === 0`);
  await browser.press(".panel .choices button", "Likely");
  await browser.see(`/^\\d+%$/.test(document.querySelector(".suggestions b")?.textContent)`, "chances");
  await browser.press(".suggestions button");
  await browser.see(`${bans} === 1`);
  await browser.press(".panel .choices button", "Best");
});

test("while practising, the other team answers by itself", async () => {
  await open("draft");
  await browser.press(".series button", "Practice");
  await browser.see(`document.querySelector(".plan-name").value.startsWith("Practice against") && ${bans} === 0`);
  await browser.press(".suggestions button");
  await browser.see(`${bans} === 2 && document.querySelector(".said")`, "an answer");
  await browser.press(".panel footer button", "Undo");
  await browser.see(`${bans} === 0`, "back to my own move");
  await browser.press(".suggestions button");
  await browser.see(`${bans} === 2`, "another answer");
  await browser.press(".series button", "Practice");
  await browser.see(`document.querySelector(".series button[aria-pressed=false]")?.textContent && ${bans} === 2`);
  await browser.press(".suggestions button");
  await browser.see(`${bans} === 3`);
  await wait(1800);
  assert.equal(await browser.run(`return ${bans}`), 3, "nobody else moves any more");
});

test("the search opens what is pressed", async () => {
  await open("home");
  await browser.press("#find-all");
  await browser.see(`document.activeElement?.matches("dialog input")`);
  await browser.type("mid-1");
  await browser.press("dialog li a", "mid-1");
  await browser.see(`location.hash === "#/champion/mid/mid-1" && !document.querySelector("dialog")`);
});

test("an opponent can be prepared for, and is only deleted after a question", async () => {
  await open("prep/new/T3");
  await browser.see(`/^#\\/prep\\/prep-/.test(location.hash) && document.querySelector("main h1")?.textContent.includes("T3") && ${SETTLED}`);
  await browser.press("main button", "Delete");
  await browser.press("dialog button", "Cancel");
  await browser.see(`!document.querySelector("dialog") && location.hash.startsWith("#/prep/prep-")`);
  await browser.press("main button", "Delete");
  await browser.press("dialog .primary");
  await browser.see(`!document.querySelector("dialog") && !location.hash.startsWith("#/prep/prep-") && ${SETTLED}`);
  const left = await browser.run(`return Object.values((await (await fetch("/api/preps")).json()).preps).map(({ opponent }) => opponent)`);
  assert.ok(!left.includes("T3"), `still there: ${left}`);
});

test("the data page says how right the app is", async () => {
  await open("data");
  const text = await browser.run(`return document.querySelector("main").innerText`);
  assert.match(text, /600 professional games from 2026/);
  assert.ok(await browser.run(`return document.querySelectorAll(".trust .square").length === document.querySelectorAll(".trust tbody tr").length`));
  await browser.press("main button", "Get the newest games");
  await browser.see(`document.querySelector("main [role=alert]")?.textContent.includes("Could not reach")`, "what went wrong");
  await browser.see(`!document.querySelector("main .primary").disabled`, "another try");
});

describe("on a phone", () => {
  before(() => browser.resize(390, 844));
  after(() => browser.resize(1440, 900));
  test("no page is wider than the screen", async () => {
    await open("home");
    for (const address of Object.values(PAGES)) {
      await browser.run(`location.hash = "#/${address}"`);
      await browser.see(`document.querySelector('.link.on')?.dataset.page === "${address}" && ${SETTLED}`, address);
      assert.ok((await browser.run("return document.documentElement.scrollWidth - document.documentElement.clientWidth")) <= 0, `${address} is too wide`);
    }
  });
});

test("without any data, the app offers to set itself up", async () => {
  const empty = await startApp("--empty");
  try {
    await browser.go(`${empty.address}/#/draft`);
    await browser.see(`document.querySelector("main h1")?.textContent === "Welcome" && ${SETTLED}`);
    await browser.press("main button", "Set up LeagueAnalyst");
    await browser.see(`document.querySelector("main [role=alert]")?.textContent.includes("Could not reach")`);
  } finally {
    empty.stop();
  }
});
