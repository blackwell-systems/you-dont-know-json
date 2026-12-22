"use strict";
document.documentElement.classList.add("js");
const $ = (s, el = document) => el.querySelector(s), $$ = (s, el = document) => [...el.querySelectorAll(s)];
const still = matchMedia("(prefers-reduced-motion: reduce)");
const press = (group, chosen) => group.forEach(b => b.setAttribute("aria-pressed", b === chosen));

// The cover's braces, from the inside out: tip, height, color.
const tunnel = $(".tunnel");
[[640, 640, "#fbeed6"], [880, 890, "#13264b"], [1204, 1190, "#f58112"], [1620, 1560, "#62a7c9"]].forEach(([x, h, c], i) => {
  const pair = document.createElement("div");
  pair.className = "pair";
  pair.style = `--x:${x};--h:${h};--c:${c};--i:${i};--d:${i + 1}`;
  const one = '<svg viewBox="0 0 360 1000"><use href="#brace"/></svg>';
  pair.innerHTML = `<div>${one}${one}</div>`;
  tunnel.append(pair);
});

const root = document.documentElement, turn = $(".turn");
addEventListener("pointermove", e => {
  if (still.matches || e.pointerType === "touch") return;
  const x = e.clientX / innerWidth - .5, y = e.clientY / innerHeight - .5;
  tunnel.style.setProperty("--mx", (-x * 14).toFixed(2));
  tunnel.style.setProperty("--my", (-y * 14).toFixed(2));
  turn.style.setProperty("--ry", (x * 34).toFixed(1));
  turn.style.setProperty("--rx", (-y * 14).toFixed(1));
}, {passive: true});
const bar = $(".bar");
const scrolled = () => {
  bar.classList.toggle("on", scrollY > innerHeight * .8);
  if (!still.matches) tunnel.style.setProperty("--s", Math.min(scrollY / innerHeight, 1.2) * 9);
};
addEventListener("scroll", scrolled, {passive: true});
scrolled();

// The quiz: every answer is right for somebody.
const replies = {
  ten: ["Right, if you’re SQLite.", "Python and your browser say 1000, and Go’s newer package refuses the text."],
  thousand: ["Right, if you’re Python, or this browser.", "SQLite says 10, and Go’s newer package refuses the text."],
  error: ["Right, if you’re Go’s newer package, json/v2.", "SQLite says 10. Python says 1000. Neither one reports a problem."]
};
$$(".answers button").forEach((b, _, all) => b.addEventListener("click", () => {
  press(all, b);
  const [first, rest] = replies[b.dataset.a];
  $(".reveal").innerHTML = `<span class="pop"><strong>${first}</strong> ${rest} Nobody broke a rule. <a href="#lab">Try some more</a></span>`;
  $(".doc").className = `doc ${b.dataset.a}`;
}));

// Recorded answers: Python 3.12.9 (json.loads, json.dumps) and SQLite 3.47.1 (->>, json).
const cases = [
  {name: "The repeated name", key: "amount", text: '{"order":"A-1042","amount":10,"amount":1000}',
    py: ["1000", '{"order": "A-1042", "amount": 1000}'], sq: ["10", '{"order":"A-1042","amount":10,"amount":1000}'],
    why: "The standard says names should be unique, not that they must be. If one program approves a refund and another pays it, the difference is $990. Chapter 1 shows how to catch it."},
  {name: "The long ID", key: "id", text: '{"id":9007199254740993}',
    py: ["9007199254740993", '{"id": 9007199254740993}'], sq: ["9007199254740993", '{"id":9007199254740993}'],
    why: "JavaScript stores every JSON number as a double, so the last digit becomes a 2, with no warning. That can be somebody else’s account. Chapter 1 shows where the limit is."},
  {name: "The one that isn’t", key: "rate", text: '{"rate":1.0}',
    py: ["1.0", '{"rate": 1.0}'], sq: ["1.0", '{"rate":1.0}'],
    why: "Same number, different text. JavaScript writes back 1, so a signature over the original bytes no longer matches. Chapter 8 explains what to sign instead."},
  {name: "The huge number", key: "distance", text: '{"distance":1e400}',
    py: ["inf", '{"distance": Infinity}'], sq: ["Inf", '{"distance":1e400}'],
    why: "The text is valid JSON. JavaScript reads Infinity and writes back null. Python writes Infinity, which is not JSON at all."},
  {name: "Not a number", key: "score", text: '{"score":NaN}',
    py: ["nan", '{"score": NaN}'], sq: [null, "Not valid JSON"],
    why: "This one is not JSON. Your browser and SQLite refuse it. Python accepts it by default, and writes it back out for the next program to choke on."}
];
const text = $("#text"), cards = {js: $("[data-r=js]"), py: $("[data-r=py]"), sq: $("[data-r=sq]")};
let current = cases[0];
const show = (card, value, back, wrote = true) => {
  const v = $(".value", card), b = $(".back", card);
  if (v.textContent !== value) { card.classList.remove("bump"); void card.offsetWidth; card.classList.add("bump"); }
  v.textContent = value;
  v.classList.toggle("short", value.length < 5);
  b.textContent = wrote ? "Writes back " : "";
  if (wrote) b.append(Object.assign(document.createElement("code"), {textContent: back})); else b.textContent = back;
};
function run() {
  const original = text.value.trim() === current.text;
  try {
    const value = JSON.parse(text.value);
    const own = value !== null && typeof value === "object" && Object.hasOwn(value, current.key);
    const read = own ? value[current.key] : value;
    show(cards.js, typeof read === "number" ? String(read) : JSON.stringify(read), JSON.stringify(value));
  } catch (error) {
    show(cards.js, "Refused", error.message, false);
  }
  for (const who of ["py", "sq"]) {
    const card = cards[who], [value, back] = current[who];
    card.classList.toggle("stale", !original);
    if (original) show(card, value ?? "Refused", back, value !== null);
    else show(card, value ?? "Refused", "Recorded for the original text. Yours is different.", false);
  }
  $(".why").textContent = original ? current.why : "You’re off the map: only JavaScript is reading your text. Pick a document above to bring the others back.";
}
const buttons = cases.map(c => {
  const b = Object.assign(document.createElement("button"), {type: "button", textContent: c.name});
  b.addEventListener("click", () => { current = c; text.value = c.text; press(buttons, b); run(); });
  return b;
});
$(".cases").append(...buttons);
press(buttons, buttons[0]);
text.addEventListener("input", run);
run();

// The book's own pages, in the theme that was chosen.
const themes = $(".themes"), spread = $(".spread"), swatches = $$(".swatches button");
let turning;
swatches.forEach(b => b.addEventListener("click", () => {
  const t = b.dataset.t;
  if (themes.dataset.theme === t) return;
  press(swatches, b);
  themes.dataset.theme = t;
  const next = [19, 147].map(n => Object.assign(new Image(), {src: `img/${t}-${n}.webp`}));
  const swap = () => { $$("img", spread).forEach((img, i) => { img.src = next[i].src; }); spread.classList.remove("flip"); };
  clearTimeout(turning);
  if (still.matches) return swap();
  spread.classList.add("flip");
  turning = setTimeout(() => Promise.allSettled(next.map(i => i.decode())).then(() => { if (themes.dataset.theme === t) swap(); }), 230);
}));

// The relaunch code stops working at the end of January 6, Mountain time.
if (Date.now() < Date.parse("2027-01-07T06:59:00Z")) {
  $(".deal").hidden = false;
  $(".price").classList.add("has-deal");
  $(".buy").href += "?code=RELAUNCH15";
}
