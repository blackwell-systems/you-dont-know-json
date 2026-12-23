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
  for (const a of document.getAnimations()) if (a.currentTime < 3800) a.currentTime = 3800;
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
// Point at the characters that only this reader got differently.
const mark = (value, odd) => !odd || odd.length !== value.length ? [value] : [...value].map((c, i) =>
  c === odd[i] ? c : Object.assign(document.createElement("mark"), {textContent: c}));
const show = (card, value, back, wrote = true, odd = "") => {
  const v = $(".value", card), b = $(".back", card);
  if (v.textContent !== value) { card.classList.remove("bump"); void card.offsetWidth; card.classList.add("bump"); }
  v.replaceChildren(...mark(value, odd));
  v.classList.toggle("short", value.length < 5);
  b.textContent = wrote ? "Writes back " : "";
  if (wrote) b.append(Object.assign(document.createElement("code"), {textContent: back})); else b.textContent = back;
};
// Color the text behind the transparent field: names, values, punctuation.
const escape = t => t.replace(/[&<]/g, c => ({"&": "&amp;", "<": "&lt;"})[c]);
const paint = () => {
  $(".paint").innerHTML = escape(text.value).replace(/("(?:[^"\\\n]|\\.)*")(\s*:)?|[-\w.+]+/g, (all, string, colon) =>
    string ? (colon ? `<b>${string}</b>${colon}` : `<u>${string}</u>`) : `<i>${all}</i>`) + "\u200b";
};
function run() {
  paint();
  const original = text.value.trim() === current.text;
  try {
    const value = JSON.parse(text.value);
    const own = value !== null && typeof value === "object" && Object.hasOwn(value, current.key);
    const read = own ? value[current.key] : value;
    show(cards.js, typeof read === "number" ? String(read) : JSON.stringify(read), JSON.stringify(value), true, original && current.py[0] === current.sq[0] ? current.py[0] : "");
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

// The book's own pages. The chosen theme floods in from its name.
const themes = $(".themes"), spread = $(".spread"), swatches = $$(".swatches button");
let turning;
swatches.forEach(b => b.addEventListener("click", () => {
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

// The eye in the corner watches the pointer, and a dot marks where the reader is.
const pupil = $(".brand circle");
addEventListener("pointermove", e => {
  if (still.matches || e.pointerType === "touch") return;
  const b = pupil.ownerSVGElement.getBoundingClientRect(), dx = e.clientX - b.x - b.width / 2, dy = e.clientY - b.y - b.height / 2, far = Math.hypot(dx, dy) || 1;
  const pull = Math.min(far / 160, 1);
  pupil.style.translate = `${(dx / far * 62 * pull).toFixed(1)}px ${(dy / far * 120 * pull).toFixed(1)}px`;
}, {passive: true});
const places = $$('.bar nav a[href^="#"]:not(.pill)');
for (const id of ["#lab", "#themes", "#chapters"]) new IntersectionObserver(([{isIntersecting}]) => {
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
