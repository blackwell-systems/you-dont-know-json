"use strict";
const $ = (s, el = document) => el.querySelector(s), $$ = (s, el = document) => [...el.querySelectorAll(s)];
const still = matchMedia("(prefers-reduced-motion: reduce)");
const press = (group, chosen) => group.forEach(b => b.setAttribute("aria-pressed", b === chosen));

const tunnel = $(".tunnel");
const root = document.documentElement, turn = $(".turn");
// The braces follow the pointer once they have opened.
let open = !root.classList.contains("bloom");
$(".bar").addEventListener("animationend", () => { open = true; });
// Anyone in a hurry can skip to the moment it opens.
const skip = () => {
  if (open) return;
  for (const a of document.getAnimations()) if (a.currentTime < 4250) a.currentTime = 4250;
};
for (const kind of ["pointerdown", "keydown", "wheel", "touchmove"]) addEventListener(kind, skip, {passive: true});
addEventListener("pointermove", e => {
  if (!open || still.matches || e.pointerType === "touch") return;
  const x = e.clientX / innerWidth - .5, y = e.clientY / innerHeight - .5;
  tunnel.style.setProperty("--mx", (-x * 14).toFixed(2));
  tunnel.style.setProperty("--my", (-y * 14).toFixed(2));
  turn.style.setProperty("--ry", (x * 34).toFixed(1));
  turn.style.setProperty("--rx", (-y * 14).toFixed(1));
}, {passive: true});
const bar = $(".bar");
const scrolled = () => {
  bar.classList.toggle("on", scrollY > 30);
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
// odd names the one reader that differs from the other two, or "none" when no two agree.
const cases = [
  {name: "The repeated name", key: "amount", text: '{"order":"A-1042","amount":10,"amount":1000}', odd: "sq",
    py: ["1000", '{"order": "A-1042", "amount": 1000}'], sq: ["10", '{"order":"A-1042","amount":10,"amount":1000}'],
    why: "The standard says names should be unique, not that they must be. If one program approves a refund and another pays it, the difference is $990. Chapter 1 shows how to catch it."},
  {name: "The long ID", key: "id", text: '{"id":9007199254740993}', odd: "js",
    py: ["9007199254740993", '{"id": 9007199254740993}'], sq: ["9007199254740993", '{"id":9007199254740993}'],
    why: "JavaScript stores every JSON number as a double, so the last digit becomes a 2, with no warning. That can be somebody else’s account. Chapter 1 shows where the limit is."},
  {name: "Not a number", key: "score", text: '{"score":NaN}', odd: "none",
    py: ["nan", '{"score": NaN}'], sq: ["null", '{"score":null}'],
    why: "This one is not JSON. Your browser refuses it. Python accepts it by default, and writes it back out for the next program to choke on. SQLite turns it into null and carries on."},
  {name: "The one that isn’t", key: "rate", text: '{"rate":1.0}', odd: "js",
    py: ["1.0", '{"rate": 1.0}'], sq: ["1.0", '{"rate":1.0}'],
    why: "Same number, different text. JavaScript writes back 1, so a signature over the original bytes no longer matches. Chapter 8 explains what to sign instead."},
  {name: "The trailing comma", key: "retries", text: '{"retries":3,}', odd: "sq",
    py: [null, "Expecting property name enclosed in double quotes: line 1 column 14 (char 13)"], sq: ["3", '{"retries":3}'],
    why: "Not JSON either: the grammar has no trailing comma. Your browser and Python refuse it. SQLite also reads JSON5, so it takes the comma and answers 3."}
];
const text = $("#text"), cards = {js: $("[data-r=js]"), py: $("[data-r=py]"), sq: $("[data-r=sq]")};
const who = {js: "JavaScript", py: "Python", sq: "SQLite"};
const bench = $(".bench"), ask = $(".ask"), onward = $(".onward"), result = $(".result");
// What the visitor called for each document: a reader, "none", or "skip" when they looked without calling it.
const calls = new Map();
let current = cases[0];
// Point at the characters that only this reader got differently.
const mark = (value, odd) => !odd || odd.length !== value.length ? [value] : [...value].map((c, i) =>
  c === odd[i] ? c : Object.assign(document.createElement("mark"), {textContent: c}));
const show = (card, value, back, wrote = true, odd = "") => {
  const v = $(".value", card), b = $(".back", card);
  if (v.textContent !== value) { card.classList.remove("bump"); void card.offsetWidth; card.classList.add("bump"); }
  v.replaceChildren(...mark(value, odd));
  v.classList.toggle("short", value.length < 5);
  v.classList.toggle("long", value.length > 10);
  b.textContent = wrote ? "Writes back " : "";
  if (!wrote) { b.textContent = back; return; }
  // The written text breaks after a comma, where a reader would break it, and a short piece is never split.
  const code = document.createElement("code");
  (back.match(/[^,]*,?/g) || []).filter(Boolean).forEach((piece, i) => {
    if (i) code.append(document.createElement("wbr"));
    code.append(Object.assign(document.createElement("span"), {textContent: piece, className: piece.length < 26 ? "whole" : ""}));
  });
  b.append(code);
};
// Color the text behind the transparent field: names, values, punctuation.
const escape = t => t.replace(/[&<]/g, c => ({"&": "&amp;", "<": "&lt;"})[c]);
const paint = () => {
  $(".paint").innerHTML = escape(text.value).replace(/("(?:[^"\\\n]|\\.)*")(\s*:)?|[-\w.+]+/g, (all, string, colon) =>
    string ? (colon ? `<b>${string}</b>${colon}` : `<u>${string}</u>`) : `<i>${all}</i>`) + "\u200b";
};
const picks = Object.keys(cards).map(r => {
  const b = Object.assign(document.createElement("button"), {type: "button", className: "pick", textContent: `Pick ${who[r]}`});
  b.dataset.pick = r;
  cards[r].append(b);
  return b;
}).concat($(".pick.none"));
function run() {
  paint();
  const original = text.value.trim() === current.text, call = calls.get(current), covered = !call;
  bench.classList.toggle("covered", covered);
  for (const r in cards) cards[r].classList.toggle("odd", !covered && original && current.odd === r);
  [...picks, $(".showme")].forEach(b => { b.hidden = !covered; });
  // After the last document the same button carries the score and leads to the card below.
  const {done, called, right} = score();
  onward.hidden = covered || (done && !called);
  onward.textContent = done ? `Your score: ${right} of ${cases.length}` : "Next document";
  buttons.forEach((b, i) => {
    const said = calls.get(cases[i]);
    b.className = !said ? "" : said === "skip" ? "seen" : said === cases[i].odd ? "right" : "wrong";
    $(".state", b).textContent = !said ? "" : said === "skip" ? ", seen" : said === cases[i].odd ? ", called right" : ", called wrong";
  });
  if (covered) {
    for (const r in cards) { cards[r].classList.remove("stale", "bump"); show(cards[r], "?", "", false); }
    ask.textContent = "Pick the odd one out.";
    $(".why").textContent = "";
    return;
  }
  const answer = current.odd === "none" ? "All three differ." : `${who[current.odd]} is the odd one out.`;
  ask.textContent = !original ? "Your own document." : call === "skip" ? answer : call === current.odd ? `Right. ${answer}` : `No. ${answer}`;
  try {
    const value = JSON.parse(text.value);
    const own = value !== null && typeof value === "object" && Object.hasOwn(value, current.key);
    const read = own ? value[current.key] : value;
    // A long value of the visitor's own is cut short in the large type; what is written back shows all of it.
    const said = typeof read === "number" ? String(read) : JSON.stringify(read);
    show(cards.js, said.length > 16 ? `${said.slice(0, 15)}…` : said, JSON.stringify(value), true, original && current.py[0] === current.sq[0] ? current.py[0] : "");
  } catch (error) {
    show(cards.js, "Refused", error.message, false);
  }
  for (const r of ["py", "sq"]) {
    const card = cards[r], [value, back] = current[r];
    card.classList.toggle("stale", !original);
    if (original) show(card, value ?? "Refused", back, value !== null);
    else show(card, value ?? "Refused", "Recorded for the original text. Yours is different.", false);
  }
  $(".why").textContent = original ? current.why : "You’re off the map: only JavaScript is reading your text. Pick a document above to bring the others back.";
}
// The score, once every document has been opened and at least one was called.
const score = () => {
  const called = cases.filter(c => calls.has(c) && calls.get(c) !== "skip");
  return {done: cases.every(c => calls.has(c)), called: called.length, right: called.filter(c => calls.get(c) === c.odd).length};
};
const tally = () => {
  const {done, called, right} = score();
  if (!done || !called || !result.hidden) return;
  $(".total b").textContent = right;
  $(".verdict").textContent = right === cases.length ? "A clean sheet. The free chapter is where it gets harder."
    : right > 2 ? "Close. The free chapter explains most of these." : "The three programs can’t agree either. The free chapter explains why.";
  result.dataset.right = right;
  result.hidden = false;
  // The page below has moved down, so the pinned sections measure themselves again.
  dispatchEvent(new Event("resize"));
};
const settle = said => {
  if (calls.has(current)) return;
  calls.set(current, said);
  run();
  tally();
};
const go = c => { current = c; text.value = c.text; press(buttons, buttons[cases.indexOf(c)]); $(".named").textContent = c.name; run(); };
const buttons = cases.map((c, i) => {
  const b = Object.assign(document.createElement("button"), {type: "button"});
  b.innerHTML = `<span class="vh">Document </span>${i + 1}<span class="vh">: ${c.name}</span><span class="vh state"></span>`;
  b.addEventListener("click", () => go(c));
  return b;
});
$(".cases").append(...buttons, Object.assign(document.createElement("p"), {className: "named"}));
picks.forEach(b => b.addEventListener("click", () => {
  settle(b.dataset.pick);
  (onward.hidden ? text : onward).focus({preventScroll: true});
}));
$(".showme").addEventListener("click", () => { settle("skip"); (onward.hidden ? text : onward).focus({preventScroll: true}); });
onward.addEventListener("click", () => {
  if (!result.hidden) {
    result.scrollIntoView({block: "center", behavior: still.matches ? "auto" : "smooth"});
    return $(".taste").focus({preventScroll: true});
  }
  const from = cases.indexOf(current);
  go(cases.find((c, i) => i > from && !calls.has(c)) || cases.find(c => !calls.has(c)));
  picks[0].focus({preventScroll: true});
});
// Anyone who edits the text before calling it has looked.
text.addEventListener("input", () => { if (calls.has(current)) run(); else settle("skip"); });
$(".call").hidden = false;
go(cases[0]);

// Sharing the score goes through the phone's own share sheet, or else the clipboard. Nothing is sent from here.
const share = $(".share"), link = $("link[rel=canonical]").href;
if (!navigator.share && !navigator.clipboard) share.hidden = true;
share.addEventListener("click", async () => {
  const words = `I called ${result.dataset.right} of 5 on You Don’t Know JSON: five small documents that JavaScript, Python and SQLite read differently.`;
  try {
    if (navigator.share) return await navigator.share({text: words, url: link});
    await navigator.clipboard.writeText(`${words} ${link}`);
  } catch { return; }
  share.textContent = "Copied, paste it anywhere";
  setTimeout(() => { share.textContent = "Share your score"; }, 1800);
});

// The book's own pages. The chosen theme floods in from its name.
const themes = $(".themes"), spread = $(".spread"), swatches = $$(".swatches button");
let turning;
const fold = $(".fold"), frame = $(".frame"), get = $(".get");
swatches.forEach((b, i) => b.addEventListener("click", () => {
  if (fold.classList.contains("folding")) return visit(i);
  const t = b.dataset.t;
  if (themes.dataset.theme === t) return;
  press(swatches, b);
  const next = [19, 147].map(n => Object.assign(new Image(), {src: `img/${t}-${n}.webp`}));
  const old = getComputedStyle(themes).backgroundColor;
  themes.dataset.theme = t;
  const swap = () => { $$("img", spread).forEach((img, i) => { img.src = next[i].src; }); spread.classList.remove("flip"); };
  clearTimeout(turning);
  if (still.matches) return swap();
  const color = getComputedStyle(themes).getPropertyValue("--bg"), box = themes.getBoundingClientRect(), from = b.getBoundingClientRect();
  $$(".ink", themes).forEach(i => i.remove());
  const ink = Object.assign(document.createElement("i"), {className: "ink"});
  ink.style = `background:${color};--ix:${from.x + 12 - box.x}px;--iy:${from.y + from.height / 2 - box.y}px`;
  themes.style.background = old;
  ink.addEventListener("animationend", () => { themes.style.background = ""; ink.remove(); });
  themes.prepend(ink);
  spread.classList.add("flip");
  turning = setTimeout(() => Promise.allSettled(next.map(i => i.decode())).then(() => { if (themes.dataset.theme === t) swap(); }), 230);
}));

// The pinned scene. The line down the middle of the brace is where one panel gives way to the next.
const scene = $(".scene"), stage = $(".stage"), wipers = $$(".wiper"), lost = $(".lost");
const spine = [[.3, 0], [.2, .13], [.18, .2], [.18, .37], [.15, .45], [.07, .5], [.15, .55], [.18, .63], [.18, .8], [.2, .87], [.3, 1]];
const part = (p, a, b) => Math.min(Math.max((p - a) / (b - a), 0), 1);
let at = 0, moving = false;
function draw() {
  const W = stage.clientWidth, H = stage.clientHeight, h = innerHeight * 1.5, w = h * .36, top = innerHeight * -.25;
  const sweeps = [part(at, .073, .32), 1 - part(at, .45, .685)];
  sweeps.forEach((t, i) => {
    const x = W + 20 - t * (W + w + 40), panel = $(i ? ".three" : ".two"), edge = [];
    for (const [u, v] of spine) edge.push(`${(i ? x + w - u * h : x + u * h).toFixed(1)}px ${(top + v * h).toFixed(1)}px`);
    const far = i ? -9 : W + 9;
    panel.style.clipPath = `polygon(${edge.join()},${far}px ${H + h}px,${far}px ${-h}px)`;
    wipers[i].style.transform = `translate3d(${x.toFixed(1)}px,0,0)${i ? " scaleX(-1)" : ""}`;
    wipers[i].style.visibility = t > 0 && t < 1 ? "visible" : "hidden";
  });
  if (sweeps[0] > .9) lost.classList.add("gone"); else if (sweeps[0] < .3) lost.classList.remove("gone");
  const three = $(".three");
  if (sweeps[1] < .22) three.classList.add("found"); else if (sweeps[1] > .75) three.classList.remove("found");
}
// The dot leaps from the end of the road to the middle of the screen, swells, and opens.
const drop = $(".drop"), walker = $(".walker"), lab = $(".lab");
const mix = (a, b, t) => a + (b - a) * t;
function leave() {
  const t = part(at, .81, .985), W = stage.clientWidth, H = stage.clientHeight, on = t > 0;
  scene.classList.toggle("leaving", on);
  drop.style.visibility = on && t < 1 ? "visible" : "hidden";
  stage.style.visibility = t === 1 ? "hidden" : "";
  // Hold the demo still behind the window until the page has caught up with it.
  const below = scene.getBoundingClientRect().bottom - innerHeight;
  lab.style.transform = on && below > 0 ? `translateY(${-below}px)` : "";
  if (!on) { stage.style.maskImage = ""; return; }
  const box = walker.getBoundingClientRect(), frame = stage.getBoundingClientRect(), small = box.width / 2;
  const go = part(t, 0, .36), ease = go * go * (3 - 2 * go), reach = Math.hypot(W, H) / 2 + 40;
  const x = mix(box.x + small - frame.x, W / 2, ease);
  const y = mix(box.y + small - frame.y, H / 2, ease) - Math.sin(go * Math.PI) * H * .2;
  const swell = part(t, .3, .9), hole = part(t, .44, 1);
  const outer = mix(small, small * 2.6, ease) + swell ** 2.4 * reach * 1.15, inner = hole ** 2.1 * reach;
  drop.style.clipPath = `circle(${outer.toFixed(1)}px at ${x.toFixed(1)}px ${y.toFixed(1)}px)`;
  stage.style.maskImage = inner > 1 ? `radial-gradient(circle at ${x.toFixed(1)}px ${y.toFixed(1)}px,#0000 ${inner.toFixed(1)}px,#000 ${(inner + 1).toFixed(1)}px)` : "";
}
function follow() {
  const goal = part(-scene.getBoundingClientRect().top, 0, scene.offsetHeight - innerHeight);
  at += (goal - at) * .16;
  if (Math.abs(goal - at) < .0004) at = goal;
  draw();
  leave();
  moving = at !== goal;
  if (moving) requestAnimationFrame(follow);
}
const wake = () => { if (!moving && scene.classList.contains("pinned")) { moving = true; requestAnimationFrame(follow); } };
const pin = () => {
  const on = !still.matches && innerHeight >= 540;
  scene.classList.toggle("pinned", on);
  if (on) wake(); else { at = 0; leave(); $$(".panel", scene).forEach(p => { p.style.clipPath = ""; }); }
};
addEventListener("scroll", wake, {passive: true});
addEventListener("resize", pin);
still.addEventListener("change", pin);
pin();

const places = $$('.bar nav a[href^="#"]:not(.pill)');

// Chapters into pages, pages through five themes, and the closed book onto the last screen.
const parts = $(".parts"), tone = $(".tone"), words = $(".themes .say"), items = $$(".parts li"), around = $$(".parts h3, .hint, .tally, .langs"), leaves = $(".leaves"), book = $(".get .book");
const colors = {dark: "#071321", "tokyo-night": "#1a1b26", "gruvbox-dark": "#282828", "catppuccin-latte": "#eff1f5", light: "#ffffff"};
const order = swatches.map(b => b.dataset.t), pages = $$("img", spread), begin = i => .215 + i * .118, smooth = t => t * t * (3 - 2 * t);
leaves.innerHTML = items.map((_, i) => `<b class="leaf">${i + 1}</b>`).join("");
const leaf = $$(".leaf", leaves);
let spot = null, shown = "dark", here = 0, going = false;
// Where the open book lies, measured with its pages flat.
const survey = () => {
  spread.style.cssText = "--turn:0"; words.style.cssText = "";
  const f = frame.getBoundingClientRect(), box = pages.map(p => p.getBoundingClientRect());
  spot = {
    page: box.map(b => ({x: b.x + b.width / 2 - f.x, y: b.y + b.height / 2 - f.y})),
    w: pages[0].offsetWidth, h: pages[0].offsetHeight,
    x: (box[0].x + box[1].right) / 2 - f.x, y: (box[0].y + box[1].bottom) / 2 - f.y
  };
};
const wear = t => {
  if (t === shown) return;
  shown = t;
  themes.dataset.theme = t;
  press(swatches, swatches[order.indexOf(t)]);
  pages.forEach((img, i) => { img.src = `img/${t}-${[19, 147][i]}.webp`; });
};
function turnOver() {
  const p = here, W = frame.clientWidth, H = frame.clientHeight, reach = Math.hypot(W, H);
  const gather = part(p, .015, .185), leaving = part(p, .845, .985), f = frame.getBoundingClientRect();
  fold.classList.toggle("lifting", gather > 0);
  // Once the questions have faded they can no longer be reached or pressed.
  if (parts.inert !== gather > .3) parts.inert = gather > .3;
  // The part names and the tally go with the questions, so nothing is left showing round the pages.
  [...items, ...around].forEach(el => { el.style.opacity = gather ? 1 - part(gather, .3, .7) : ""; });
  // The numbers lift off, grow into pages and land on the open book.
  const small = 32 / (spot.h * .6);
  leaf.forEach((el, i) => {
    const t = part(gather, i * .032, i * .032 + .56), e = smooth(t), from = items[i].getBoundingClientRect(), to = spot.page[i % 2];
    const size = mix(small, 1, e), lean = i % 2 ? 3 : -3, side = i % 2 ? 1 : -1;
    const x = mix(from.x - f.x + 13, to.x, e), y = mix(from.y - f.y + 34, to.y, e) - Math.sin(t * Math.PI) * H * .12;
    el.style.cssText = `width:${spot.w}px;height:${spot.h}px;font-size:${spot.h * .6}px;--b:${part(t, .08, .4).toFixed(2)};`
      + `visibility:${gather > 0 && gather < 1 ? "visible" : "hidden"};opacity:${1 - part(gather, .93, 1)};`
      + `transform:translate(${(x - spot.w / 2).toFixed(1)}px,${(y - spot.h / 2).toFixed(1)}px) rotate(${(mix(0, lean, e) + Math.sin(t * Math.PI) * 24 * side).toFixed(1)}deg) scale(${size.toFixed(3)})`;
  });
  // Each theme floods out from the book while its pages turn.
  let now = 0;
  for (let i = 1; i < order.length; i++) if (p > begin(i)) now = i;
  const flood = now ? part(p, begin(now), begin(now) + .066) : part(p, .125, .195);
  frame.style.background = now ? colors[order[now - 1]] : "none";
  tone.style.background = colors[order[now]];
  tone.style.clipPath = `circle(${(smooth(flood) * reach).toFixed(1)}px at ${spot.x.toFixed(0)}px ${spot.y.toFixed(0)}px)`;
  wear(order[now && flood < .5 ? now - 1 : now]);
  const shut = smooth(part(leaving, 0, .4)), quarter = now ? (flood < .5 ? flood : 1 - flood) * 2 * 82 : 0;
  // At the end the book closes to a line, and the line turns round as the real one.
  const below = fold.getBoundingClientRect().bottom - innerHeight;
  get.style.transform = leaving && below > 0 ? `translateY(${-below}px)` : "";
  const goal = book.getBoundingClientRect(), gx = goal.x + goal.width / 2 - f.x, gy = goal.y + goal.height / 2 - f.y;
  const enter = part(p, .165, .215);
  words.style.cssText = `opacity:${enter * (1 - part(leaving, 0, .22))};transform:translateX(${((1 - smooth(enter)) * -60).toFixed(1)}px)`;
  spread.style.cssText = `--turn:${Math.max(quarter, shut * 76).toFixed(1)};opacity:${gather === 1 ? 1 - part(shut, .78, .96) : part(gather, .86, .94)};`
    + `transform:translate(${((gx - spot.x) * shut).toFixed(1)}px,${((gy - spot.y) * shut).toFixed(1)}px) scaleX(${mix(1, .03, part(shut, .5, 1)).toFixed(3)}) scale(${mix(1, .86, shut).toFixed(3)})`;
  const line = part(shut, .62, .92), tall = goal.height * mix(.5, 1.06, smooth(line));
  $(".spine").style.cssText = `height:${tall.toFixed(0)}px;opacity:${line};transform:translate(${(gx - 3).toFixed(1)}px,${(gy - tall / 2).toFixed(1)}px)`;
  const hole = part(leaving, .42, 1) ** 2 * reach;
  frame.style.maskImage = hole > 1 ? `radial-gradient(circle at ${gx.toFixed(0)}px ${gy.toFixed(0)}px,#0000 ${hole.toFixed(1)}px,#000 ${(hole + 1).toFixed(1)}px)` : "";
  turn.style.setProperty("--shut", leaving > 0 && leaving < 1 ? ((1 - smooth(part(leaving, .42, .92))) * -64).toFixed(1) : 0);
  frame.style.visibility = leaving === 1 ? "hidden" : "";
  $(".wrap", frame).classList.toggle("live", p > .2 && !leaving);
  // Back above the start, the chapters keep their dot only while they are still under the middle of the screen,
  // so a fast trip up the page cannot leave two dots in the menu.
  const mid = innerHeight * .45, box = p > 0 ? null : items[0].closest("section").getBoundingClientRect();
  places.forEach(a => {
    if (a.hash === "#lab") return;
    a.toggleAttribute("aria-current", p > 0 ? a.hash === (p < .17 ? "#chapters" : "#themes") && leaving < .6
      : a.hash === "#chapters" && box.top < mid && box.bottom > mid);
  });
}
const travel = () => themes.offsetHeight - innerHeight;
// How the scroll is shared out: first the questions hold still to be read, then the pages lift off slowly, then the rest.
const HOLD = .145, LIFTED = .43, OPEN = .215;
const pace = s => s < LIFTED ? part(s, HOLD, LIFTED) * OPEN : mix(OPEN, 1, part(s, LIFTED, 1));
const place = p => p < OPEN ? mix(HOLD, LIFTED, p / OPEN) : mix(LIFTED, 1, (p - OPEN) / (1 - OPEN));
function chase() {
  const goal = pace(part(-themes.getBoundingClientRect().top, 0, travel()));
  here += (goal - here) * .16;
  if (Math.abs(goal - here) < .0004) here = goal;
  turnOver();
  going = here !== goal;
  if (going) requestAnimationFrame(chase);
}
const rouse = () => { if (!going && fold.classList.contains("folding")) { going = true; requestAnimationFrame(chase); } };
function visit(i) {
  scrollTo({top: themes.getBoundingClientRect().top + scrollY + place(i ? begin(i) + .08 : .222) * travel(), behavior: "smooth"});
}
const crease = () => {
  const on = !still.matches && innerHeight >= 600;
  fold.classList.toggle("folding", on);
  if (!on) {
    for (const el of [frame, tone, spread, words, get, $(".spine"), ...items, ...around]) el.style.cssText = "";
    fold.classList.remove("lifting"); turn.style.setProperty("--shut", 0); parts.inert = false;
    return;
  }
  const chapters = $(".chapters");
  // The section is stretched to reach the foot of a tall screen while it is held, so measure it unstretched.
  chapters.style.removeProperty("--stick");
  // Hold the list in the middle of the screen if all of it fits under the menu, or else at its end.
  const list = $(".parts"), room = innerHeight - bar.offsetHeight - list.offsetHeight;
  const start = list.getBoundingClientRect().top - chapters.getBoundingClientRect().top;
  chapters.style.setProperty("--stick", `${room > 8 ? bar.offsetHeight + room / 2 - start : Math.min(0, innerHeight - chapters.offsetHeight)}px`);
  frame.style.visibility = "";
  survey(); turnOver(); rouse();
};
addEventListener("scroll", rouse, {passive: true});
addEventListener("resize", crease);
addEventListener("load", crease);
still.addEventListener("change", crease);
crease();
new IntersectionObserver((list, me) => { if (list[0].isIntersecting) { me.disconnect(); order.forEach(t => [19, 147].forEach(n => { new Image().src = `img/${t}-${n}.webp`; })); } }, {rootMargin: "100%"}).observe($(".chapters"));
// The section starts as the chapters, so its link goes to the point where the book is open.
$$('a[href="#themes"]').forEach(a => a.addEventListener("click", e => { if (fold.classList.contains("folding")) { e.preventDefault(); visit(0); } }));
if (location.hash === "#themes") addEventListener("load", () => setTimeout(() => { if (fold.classList.contains("folding")) visit(0); }, 60));

// A question gives a taste of its answer in place of the chapter's title. Hovering shows it too; a press keeps it.
$$(".parts li button").forEach(b => {
  b.setAttribute("aria-expanded", "false");
  b.addEventListener("click", () => b.setAttribute("aria-expanded", b.closest("li").classList.toggle("open")));
});

// The eye in the corner watches the pointer, and a dot marks where the reader is.
const pupil = $(".brand circle");
addEventListener("pointermove", e => {
  if (still.matches || e.pointerType === "touch") return;
  const b = pupil.ownerSVGElement.getBoundingClientRect(), dx = e.clientX - b.x - b.width / 2, dy = e.clientY - b.y - b.height / 2, far = Math.hypot(dx, dy) || 1;
  const pull = Math.min(far / 160, 1);
  pupil.style.translate = `${(dx / far * 62 * pull).toFixed(1)}px ${(dy / far * 120 * pull).toFixed(1)}px`;
}, {passive: true});
for (const id of ["#lab", "#themes", "#chapters"]) new IntersectionObserver(([{isIntersecting}]) => {
  if (id !== "#lab" && (here > 0 || (id === "#themes" && fold.classList.contains("folding")))) return;
  const link = places.find(a => a.hash === id);
  if (isIntersecting) link.setAttribute("aria-current", "true"); else link.removeAttribute("aria-current");
}, {rootMargin: "-45% 0px -50% 0px"}).observe($(id));

$(".code").addEventListener("click", async e => {
  const b = e.currentTarget;
  try { await navigator.clipboard.writeText("RELAUNCH15"); } catch { return; }
  b.textContent = "Copied"; b.classList.add("done");
  setTimeout(() => { b.textContent = "RELAUNCH15"; b.classList.remove("done"); }, 1400);
});

// The relaunch code stops working at the end of January 6, Mountain time.
if (Date.now() < Date.parse("2027-01-07T06:59:00Z")) {
  $(".deal").hidden = false;
  $(".price").classList.add("has-deal");
  $(".buy").href += "?code=RELAUNCH15";
}
