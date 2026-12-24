// Renders showcase events. It does not know whether they came from replay or live.
// Artifact text always goes through textContent.
/* global gsap */
const $ = (s) => document.querySelector(s);
const SVG = "http://www.w3.org/2000/svg";
const still = matchMedia("(prefers-reduced-motion: reduce)").matches;
function el(tag, attrs = {}, ...children) {
  const node = tag.startsWith("svg:") ? document.createElementNS(SVG, tag.slice(4)) : document.createElement(tag);
  for (const [k, v] of Object.entries(attrs)) if (v !== null && v !== undefined) node.setAttribute(k, v);
  node.append(...children.filter((c) => c !== null && c !== undefined));
  return node;
}
const num = (v) => (typeof v === "number" ? String(Number(v.toFixed(3))) : "N/A");
const speed = () => Number($("#speed").value);

/* ---------- graph ---------- */
const NODES = [["index", "index", 62, 50], ["sample", "sample mutants", 180, 50], ["split", "fb / held-out", 298, 50],
  ["select", "policy select", 416, 50], ["generate", "LLM generate", 534, 50], ["validate", "Docker validate", 652, 50],
  ["score", "score", 770, 50], ["reward", "reward", 770, 180], ["update", "policy update", 534, 180],
  ["heldout", "held-out eval", 950, 50], ["report", "report", 1110, 50]];
const at = Object.fromEntries(NODES.map(([id, , x, y]) => [id, [x, y]]));
const through = (...ids) => `M${ids.map((id) => at[id].join(" ")).join("L")}`;
function graph() {
  const svg = $("#graph");
  svg.append(el("svg:path", { d: through("index", "sample", "split", "select", "generate", "validate", "score", "heldout", "report") }),
    el("svg:path", { class: "loop", d: through("score", "reward", "update", "select") }));
  for (const [id, label, x, y] of NODES) {
    svg.append(el("svg:g", { id: `n-${id}` }, el("svg:rect", { x: x - 54, y: y - 20, width: 108, height: 40 }),
      el("svg:text", { x, y: y + 4 }, label)));
  }
  for (const [id, r] of [["trail2", 4], ["trail1", 6], ["packet", 8]]) {
    svg.append(el("svg:circle", { id, class: id === "packet" ? null : "trail", r, cx: at.index[0], cy: at.index[1] - 20 }));
  }
}
// The packet follows the drawn edges: along the pipeline, or back round the loop.
const ORDER = ["index", "sample", "split", "select", "generate", "validate", "score", "reward", "update"];
let here = "index";
function route(from, to) {
  const a = ORDER.indexOf(from), b = ORDER.indexOf(to);
  if (a >= 0 && b > a) return ORDER.slice(a + 1, b + 1);
  if (from === "update" && b >= 3) return ORDER.slice(3, b + 1);
  return [to];
}
function light(stage) {
  for (const [id] of NODES) $(`#n-${id}`).classList.toggle("on", id === stage);
  $("#graph .loop").classList.toggle("on", stage === "reward" || stage === "update");
  const stops = route(here, stage);
  here = stage;
  ["#packet", "#trail1", "#trail2"].forEach((dot, i) => {
    gsap.killTweensOf(dot);
    const move = gsap.timeline({ delay: still ? 0 : i * 0.06 });
    for (const s of stops) move.to(dot, { attr: { cx: at[s][0], cy: at[s][1] - 20 }, duration: still ? 0 : 0.45 / stops.length, ease: "none" });
  });
}

/* ---------- scenes ---------- */
let run = {}, regions = [], mutants = [];

let acting = ""; // the file the current event was read from, shown on the cursor
let agent = false;
function log(text) {
  $("#log").append(el("li", {}, text));
  while ($("#log").children.length > 6) $("#log").firstChild.remove();
}

function ripple(delay) {
  if (!still) gsap.fromTo("#cursor i", { scale: 0.2, opacity: 1 }, { scale: 1.4, opacity: 0, delay, duration: 0.4, overwrite: true });
}

/** Agent view: pan and zoom the page so the panel fills the window; returns where target lands. */
function frame(panel, target) {
  const main = $("main"), s0 = Number(gsap.getProperty(main, "scale")), x0 = Number(gsap.getProperty(main, "x")), y0 = Number(gsap.getProperty(main, "y"));
  const origin = main.getBoundingClientRect();
  const local = (node) => { // position inside main, as if it were not zoomed
    const b = node.getBoundingClientRect();
    return { x: (b.left - origin.left) / s0, y: (b.top - origin.top) / s0, w: b.width / s0, h: b.height / s0 };
  };
  const left = origin.left - x0, top = origin.top - y0;
  const p = local(panel), t = local(target), free = innerHeight * 0.56;
  const board = panel.querySelector("#board"), b = board && local(board);
  const scale = Math.max(0.6, Math.min(innerWidth * 0.92 / p.w, free / Math.min(p.h, free), 1.8));
  const x = innerWidth / 2 - left - (p.x + p.w / 2) * scale;
  // Centre the panel if it fits, otherwise its code and squares together, or what the agent is pointing at.
  const middle = p.h * scale <= free ? p.y + p.h / 2 : b ? b.y + b.h / 2 : t.y + Math.min(t.h, free / scale) / 2;
  const y = innerHeight * 0.52 - top - middle * scale;
  gsap.to(main, { x, y, scale, duration: still ? 0 : 0.6, ease: "power3.inOut", overwrite: true });
  return [left + x + (t.x + Math.min(130, t.w / 2)) * scale, top + y + t.y * scale]; // clear of the captions
}

/** Ghost cursor glides to the target, labels what it is reading, and clicks it. */
function camera(panel, target) {
  for (const p of document.querySelectorAll(".grid figure")) p.classList.toggle("active", p.id === panel);
  for (const n of document.querySelectorAll(".aim")) n.classList.remove("aim");
  const node = target ?? $(`#${panel}`);
  if (target) target.classList.add("aim");
  let x, y;
  if (agent) {
    [x, y] = frame($(`#${panel}`), node);
    log(`move → ${panel.replace("p-", "")} · click`);
  } else {
    node.scrollIntoView({ block: "nearest" });
    const box = node.getBoundingClientRect();
    x = box.left + scrollX + Math.min(60, box.width / 2);
    y = box.top + scrollY;
    if (!still) gsap.fromTo(`#${panel}`, { scale: 1.025 }, { scale: 1, duration: 0.5 });
  }
  $("#cursor span").textContent = acting;
  gsap.to("#cursor", { opacity: 1, x, y, duration: still ? 0 : 0.6, ease: "power2.inOut", overwrite: true });
  ripple(0.6);
}

/** Show a region; for a mutant, its line struck through with the mutated line typed under it. */
function showRegion(id, mutant, instant = false) {
  const region = regions.find((r) => r.id === id) ?? regions[0];
  if (!region) return null;
  $("#break").hidden = true;
  $("#where").textContent = `${region.file} lines ${region.line}–${region.end_line} · RECORDED from index.json`;
  const row = (cls, n, mark, text) => el("span", { class: cls }, `${String(n).padStart(4)} ${mark} ${text}`);
  $("#code").replaceChildren(...String(region.source ?? "").split("\n").flatMap((text, i) => {
    const n = region.line + i;
    const planted = mutants.filter((m) => m.file === region.file && m.line === n).length;
    const line = `${text}${planted ? `   ◆ ${planted} mutant(s)` : ""}`;
    if (n !== mutant?.line) return [row(null, n, " ", line)];
    if (!mutant.diff) return [row("target", n, " ", line)];
    const after = row("target", n, "+", instant ? mutant.diff.after : "");
    if (!instant) type(after, `${String(n).padStart(4)} + ${mutant.diff.after}`);
    return [row("was", n, "-", mutant.diff.before), after];
  }));
  const pre = $("#code"), changed = $("#code .target");
  pre.scrollTop = changed ? changed.offsetTop - pre.clientHeight / 2 : 0;
  return changed ?? pre;
}

/** One of these mutants with a recorded failure, by a generated test if any: its changed code and the failing test. */
function broke(ids, breaks = {}) {
  const found = ids.map((id) => mutants.find((m) => m.id === id)).filter(Boolean);
  const m = found.find((x) => x.diff && breaks[x.id]?.nodeid.includes("test_helia_")) ?? found.find((x) => x.diff && breaks[x.id]) ?? found.find((x) => breaks[x.id]) ?? found[0];
  $("#mutant-note").textContent = m ? `Killed: ${m.operator} at ${m.file}:${m.line}` : "";
  if (!m) return null;
  const line = showRegion(m.region, m);
  const why = breaks[m.id];
  if (!why) return line;
  $("#break").hidden = false;
  $("#break").textContent = `FAILED ${why.nodeid}\n${why.type}: ${why.message}`;
  return $("#break");
}

function cells() {
  for (const [list, split] of [["#feedback", "feedback"], ["#held", "heldout"]]) {
    $(list).replaceChildren(...mutants.filter((m) => m.split === split).map((m) =>
      el("li", { "data-id": m.id, class: split === "heldout" ? "unscored" : null, title: `${m.id} · ${m.file}:${m.line} · ${m.operator}` })));
  }
}

function kill(ids) {
  for (const li of document.querySelectorAll("#feedback li")) {
    const dead = ids.includes(li.dataset.id);
    if (dead && !li.classList.contains("killed") && !still) gsap.fromTo(li, { scale: 1.8, rotation: 30 }, { scale: 1, rotation: 0, duration: 0.6, ease: "back.out(3)" });
    li.classList.toggle("killed", dead);
  }
}

const widths = new Map();
function meters(box, rows) {
  const top = Math.max(1e-9, ...rows.map((r) => (Number.isFinite(r[1]) ? r[1] : 0)));
  $(box).replaceChildren(...rows.map(([key, value, text]) => {
    const bar = el("b"), to = Math.max(0.01, (Number.isFinite(value) ? value : 0) / top);
    gsap.fromTo(bar, { scaleX: widths.get(box + key) ?? 0 }, { scaleX: to, duration: still ? 0 : 0.5 });
    widths.set(box + key, to);
    return el("div", { class: "meter" }, el("span", {}, key), bar, el("span", {}, text));
  }));
}

function priorities(all) {
  const ranked = Object.entries(all).sort((a, b) => b[1] - a[1]);
  meters("#priorities", ranked.slice(0, 8).map(([k, v]) => [k, v, num(v)]));
  if (ranked.length > 8) $("#priorities").append(el("p", { class: "fine" }, `Highest 8 of ${ranked.length} regions.`));
}

function ucb({ counts, rewards }) {
  const n = Object.values(counts).reduce((a, b) => a + b, 0);
  // Same formula as helia.policy.Policy.choose.
  const score = (c) => (counts[c] ? rewards[c] / counts[c] + Math.sqrt(2 * Math.log(n) / counts[c]) : null);
  meters("#ucb", Object.keys(counts).map((c) => [c, score(c), counts[c] ? num(score(c)) : "untried"]));
}

const typing = new Map(); // one timer per element
const stopTyping = () => { for (const t of typing.values()) clearInterval(t); typing.clear(); };
function type(node, text) {
  const key = node.id || "code";
  clearInterval(typing.get(key));
  if (still) { node.textContent = text; return; }
  let n = 0;
  const each = Math.max(1, Math.ceil(text.length / (50 / speed())));
  const timerId = setInterval(() => {
    node.textContent = text.slice(0, (n += each));
    if (n >= text.length) clearInterval(timerId);
  }, 30);
  typing.set(key, timerId);
}

function limits() {
  // Flags mirror helia.executor.DockerExecutor.
  $("#limits").replaceChildren(...(run.backend === "docker" ? ["non-root (65534)", "network: none", "read-only root", "memory limit", "1 CPU", "128 pids"]
    : ["FakeExecutor (no Docker ran)"]).map((t) => el("li", {}, t)));
}

function sandbox(d) {
  limits();
  const box = run.backend === "docker" ? "container" : "fake executor";
  const steps = d.outcome === "accepted" ? [`${box} started`, "tests collected", `passed ×${run.reruns ?? "every rerun"}`, "accepted"]
    : d.outcome === "invalid" ? ["rejected before the sandbox", d.reason]
      : d.outcome === "infra" ? ["infrastructure error", d.reason]
        : [`${box} started`, d.reason, "rejected: collection failure, flaky, failing or skipped-only"];
  $("#life").replaceChildren(...steps.map((s) => el("li", { class: d.outcome === "accepted" ? null : "bad" }, s)));
  if (!still) gsap.from("#life li", { opacity: 0, x: -12, stagger: 0.25 / speed(), duration: 0.2 });
}

const DASH = { guided: "none", "one-shot": "8 4", random: "2 4", repo: "12 4 2 4", coverup: "4 8" };
function chart(series) {
  const arms = Object.entries(series.arms), points = arms.flatMap((a) => a[1]);
  const mx = Math.max(1, ...points.map((p) => p[0])), my = Math.max(1e-9, ...points.map((p) => p[1]));
  const xy = ([x, y]) => `${10 + 290 * x / mx} ${170 - 150 * y / my}`;
  const svg = el("svg:svg", { viewBox: "0 0 460 180", role: "img", "aria-label": series.label });
  arms.forEach(([arm, pts], i) => svg.append(
    el("svg:path", { class: "series", stroke: "currentColor", "stroke-dasharray": DASH[arm], d: `M${pts.map(xy).join("L")}` }),
    el("svg:path", { stroke: "currentColor", "stroke-width": 2, "stroke-dasharray": DASH[arm], d: `M310 ${16 + i * 18}h40` }),
    el("svg:text", { x: 356, y: 20 + i * 18 }, `${arm} ${num(pts.at(-1)[1])}`)));
  return el("figure", {}, el("figcaption", {}, series.label), svg);
}

const table = (head, rows) => el("div", { class: "table-wrap" }, el("table", {},
  el("thead", {}, el("tr", {}, ...head.map((h) => el("th", { scope: "col" }, h)))),
  el("tbody", {}, ...rows.map((r) => el("tr", {}, ...r.map((c) => el("td", {}, c)))))));
const ci = (v) => (Array.isArray(v) ? `${num(v[0])} to ${num(v[1])}` : "N/A");

function results(d) {
  $("#p-results").hidden = false;
  $("#cost").hidden = d.cost_usd < 0.00005; // would read $0.0000: the Gemini configs hold placeholder prices
  const money = (v) => { $("#cost").textContent = `$${v.toFixed(4)} API cost`; };
  const counter = { v: 0 };
  money(still ? d.cost_usd : 0);
  if (!still) gsap.to(counter, { v: d.cost_usd, duration: 1, onUpdate: () => money(counter.v) });
  $("#curves-out").replaceChildren(...d.curves.map(chart));
  $("#arms-out").replaceChildren(table(["Arm", "Held-out score", "95% interval", "Seeds"],
    d.arms.map((a) => [a.arm, num(a.heldout_score), ci(a.heldout_score_ci95), String(a.seeds ?? "N/A")])));
  $("#hyp").replaceChildren(table(["Comparison", "Mean difference", "95% CI", "n", "Verdict"],
    Object.entries(d.hypotheses).filter(([, h]) => h && typeof h === "object")
      .map(([k, h]) => [k, num(h.mean_difference), ci(h.ci95), String(h.n ?? "N/A"), String(h.verdict ?? "N/A")])));
  $("#leads").replaceChildren(...(d.leads.length ? d.leads.map((l) => el("li", {}, `unconfirmed bug lead: ${l.file} (${l.status})`))
    : [el("li", {}, "No unconfirmed bug leads recorded.")]));
  if (!agent) {
    $("#cursor").style.opacity = 0;
    $("#p-results").scrollIntoView({ behavior: still ? "auto" : "smooth" });
    return;
  }
  const paired = Object.values(d.hypotheses).some((h) => h?.n > 1);
  ["#curves-out", paired && "#hyp", d.leads.length && "#leads", "#arms-out"].filter(Boolean).forEach((id, i) => {
    tour.push(setTimeout(() => camera(id.slice(1), $(id)), i * 2200 / speed()));
  });
}

// kind -> [demo milliseconds (under 2s of stillness), render(event) -> narration]
const SCENES = {
  run: [1200, (e) => {
    run = e.data;
    $("#banner").textContent = run.banner ?? "";
    $("#banner").hidden = !run.banner;
    $("#pilot").textContent = run.pilot ?? "";
    $("#pilot").hidden = !run.pilot;
    $("#badge").textContent = `${run.name} · ${run.backend}`;
    return `Run ${run.name}: ${run.arms.length} arms, ${run.seeds.length} seed(s), model ${run.model}.`;
  }],
  index: [1800, (e) => {
    regions = e.data.regions;
    camera("p-code", showRegion(regions[0]?.id));
    return `Indexed ${e.data.files.length} source file(s) into ${regions.length} region(s), without importing the code.`;
  }],
  mutants: [1800, (e) => {
    mutants = e.data.mutants;
    cells();
    showRegion(regions[0]?.id);
    camera("p-code", $("#held"));
    return `Planted ${mutants.length} small bugs and sealed ${mutants.filter((m) => m.split === "heldout").length} the model never sees.`;
  }],
  arm_started: [900, (e) => {
    cells();
    widths.clear();
    for (const id of ["#ucb", "#priorities", "#test", "#life", "#limits", "#mutant-note"]) $(id).replaceChildren();
    return `Arm "${e.arm}", seed ${e.seed} begins.`;
  }],
  select: [1600, (e) => {
    priorities(e.data.priorities);
    camera("p-code", showRegion(e.data.region));
    return `Round ${e.round}: ${e.data.random ? "picked at random" : "the policy picked"} ${e.data.region}, looking for ${e.data.category} bugs.`;
  }],
  generate: [1900, (e) => {
    camera("p-test");
    type($("#test"), e.data.code ?? "The test source for this round cannot be identified from the saved files.");
    return e.arm === "coverup" ? "Round of an imported CoverUp test." : "The model writes a pytest test for that region.";
  }],
  validate: [1900, (e) => {
    // When the round was followed live, its real sandbox rows are already listed.
    if (traced.has(roundKey(e)) && $("#life").children.length) $("#life").append(el("li", { class: "bad" }, "Refused: nothing from this test is counted"));
    else sandbox(e.data);
    camera("p-sandbox");
    return e.data.outcome === "accepted" ? "The test passes on the original code every time, so it is accepted." : `Test refused, nothing from it is counted. ${e.data.reason}.`;
  }],
  score: [2400, (e) => {
    kill(e.data.killed);
    camera("p-code", broke(e.data.new, e.data.breaks) ?? $("#feedback"));
    const { killed, baseline } = e.data, all = document.querySelectorAll("#feedback li").length;
    return `${killed.length} of ${all} feedback mutants killed.${Number.isInteger(baseline) ? ` The project's own tests alone killed ${baseline}.` : ""}`;
  }],
  reward: [1200, (e) => { camera("p-policy"); return `Reward ${num(e.data.reward)} for the "${e.data.category}" choice.`; }],
  policy: [1500, (e) => { ucb(e.data); camera("p-policy"); return "The policy updates its scores and goes round the loop again."; }],
  heldout: [1900, (e) => {
    for (const li of document.querySelectorAll("#held li")) li.className = e.data.killed.includes(li.dataset.id) ? "killed" : "";
    camera("p-code", broke(e.data.killed, e.data.breaks) ?? $("#held"));
    return `Seal opened for "${e.arm}": ${e.data.killed.length} of ${e.data.total} held-out mutants killed.`;
  }],
  arm_done: [800, (e) => `Arm "${e.arm}" finished.`],
  now: [900, (e) => {
    const d = e.data, where = e.stage === "heldout" ? "Sealed mutants" : e.round ? `Round ${e.round}` : "Baseline";
    const squares = document.querySelectorAll(e.stage === "heldout" ? "#held li" : "#feedback li");
    if (d.mutant) { // one mutant just finished: show its changed line and settle its square
      const m = mutants.find((x) => x.id === d.mutant), square = [...squares].find((li) => li.dataset.id === d.mutant);
      if (m) showRegion(m.region, m, true);
      if (square) square.className = d.killed ? "killed" : "";
      if (square && !still) gsap.fromTo(square, { scale: 1.8 }, { scale: 1, duration: 0.4, ease: "back.out(3)" });
      return `${where} · ${d.text}`;
    }
    if (d.check) return `${where} · ${d.text}`;
    if (d.total) { // a new pass: every square waits for its result
      $("#break").hidden = true;
      for (const li of squares) li.className = "unscored";
    }
    if (d.done) for (const li of squares) li.classList.remove("unscored"); // no test reaches these lines
    if (e.stage === "select") {
      for (const id of ["#test", "#life"]) $(id).replaceChildren();
      priorities(d.priorities);
      showRegion(d.region);
      camera("p-policy");
    } else if (e.stage === "generate") {
      if (d.code) type($("#test"), d.code);
      camera("p-test");
    } else if (e.stage === "validate") {
      // One row per sandbox run: "started" is replaced by its result.
      const name = d.sandbox.split(/[:…]/)[0];
      const row = [...$("#life").children].find((li) => li.textContent.startsWith(name));
      if (row) row.textContent = d.sandbox;
      else $("#life").append(el("li", {}, d.sandbox));
      row?.classList.toggle("bad", /: (?!pass)/.test(d.sandbox));
      limits();
      camera("p-sandbox"); // the panel, not the row: the cursor label would hide the row above
    } else {
      camera("p-code", $(e.stage === "heldout" ? "#held" : "#feedback"));
    }
    return `${where} · ${d.text}`;
  }],
  failed: [1900, (e) => `Run stopped: ${e.data.type}: ${e.data.message}`],
  report: [9000, (e) => { results(e.data); return "Report written: compare the arms below."; }],
};

/* ---------- player ---------- */
let events = [], cursor = 0, playing = false, timer = 0, stream = null, lastEvent = 0, goodRun = null, bar = null, emergency = [];
const narrate = (t) => { $("#narration").textContent = t; $("#say").textContent = t; };
let tour = []; // pending agent-view moves

const traced = new Set(); // rounds already shown step by step as they happened
const roundKey = (e) => `${e.seed}/${e.arm}/${e.round}`;
function wanted(e) {
  const live = ["select", "generate", "validate"].includes(e.kind) && traced.has(roundKey(e));
  if (live && (e.kind !== "validate" || e.data.outcome === "accepted")) return false; // a refusal is always spelled out
  const [seed, arm] = $("#focus").value.split("|");
  if (!arm || arm === "all") return true;
  return (e.seed === null || String(e.seed) === seed) && (e.arm === null || e.arm === arm);
}

/** Apply the next wanted event; returns how long to show it, or 0 if there is none. */
function next() {
  while (cursor < events.length && !wanted(events[cursor])) cursor += 1;
  if (cursor >= events.length) return 0;
  const e = events[cursor++];
  const [base, render] = SCENES[e.kind];
  light(e.stage);
  acting = `${e.arm ?? "helia"} · reading ${e.source}`;
  if (agent) log(e.kind === "now" ? e.data.text : `read ${e.source} · ${e.kind}`);
  narrate(render(e));
  const ms = (e.data?.mutant || e.data?.check ? 600 : e.data?.priorities ? 2000 : base) / speed(); // mutants finish about once a second
  bar?.kill();
  bar = gsap.fromTo("#progress", { scaleX: 0 }, { scaleX: 1, duration: ms / 1000, ease: "none" });
  return ms;
}

let waiting = false;
function tick() {
  clearTimeout(timer);
  if (!playing) return;
  const ms = next();
  if (ms) { waiting = false; timer = setTimeout(tick, ms); return; }
  if (!stream) { stop(); return; }
  if (!waiting) { // keep something moving while the pipeline works
    bar?.kill();
    bar = gsap.fromTo("#progress", { scaleX: 0 }, { scaleX: 1, duration: 1.2, repeat: -1 });
    waiting = true;
  }
  narrate(`Pipeline working… ${Math.round((performance.now() - lastEvent) / 1000)}s since the last event.`);
  timer = setTimeout(tick, 500);
}
function play() { playing = true; $("#pause").textContent = "Pause"; tick(); }
function stop() { playing = false; waiting = false; clearTimeout(timer); bar?.pause(); }

function rewind() {
  stop();
  tour.forEach(clearTimeout);
  tour = [];
  cursor = 0;
  regions = [];
  mutants = [];
  widths.clear();
  stopTyping();
  here = "index";
  $("#p-results").hidden = true;
  for (const id of ["#code", "#test", "#life", "#ucb", "#priorities", "#feedback", "#held", "#limits", "#where", "#mutant-note", "#break"]) $(id).replaceChildren();
  $("#break").hidden = true;
}

function focusOptions() {
  const info = events.find((e) => e.kind === "run")?.data;
  if (!info) return;
  const kept = $("#focus").value;
  const arm = info.arms.includes("guided") ? "guided" : info.arms[0];
  $("#focus").replaceChildren(...info.seeds.flatMap((s) => info.arms.map((a) => el("option", { value: `${s}|${a}` }, `${a}, seed ${s}`))),
    el("option", { value: "|all" }, "everything"));
  $("#focus").value = agent ? "|all" : [...$("#focus").options].some((o) => o.value === kept) ? kept : `${info.seeds[0]}|${arm}`;
}

function start() {
  rewind();
  if ($("#from-loop").checked) { // apply setup instantly, then play from the first choice
    const first = events.findIndex((e) => e.kind === "select" && wanted(e));
    while (cursor < first) next();
  }
  play();
}

function closeStream() {
  stream?.close();
  stream = null;
  $("#source").textContent = "Source: Replay";
}

function use(list) {
  closeStream();
  $("#offer").hidden = true;
  events = list;
  traced.clear();
  focusOptions();
  rewind();
}

const fallback = () => { use(goodRun ?? emergency); start(); };

async function fetchJson(url, options) {
  const response = await fetch(url, options);
  const body = await response.json();
  if (!response.ok) throw new Error(body.error ?? response.status);
  return body;
}

async function load(id, autoplay) {
  try {
    const list = await fetchJson(`api/timeline?run=${encodeURIComponent(id)}`);
    if (!list.length) throw new Error("run has no readable manifest");
    if (list.some((e) => e.kind === "report")) goodRun = list;
    use(list);
    if (autoplay) start();
    else next();
  } catch (error) { narrate(`Could not load ${id}: ${error.message}. Emergency replay still works.`); }
}

function offer(why) {
  $("#offer span").textContent = why;
  $("#offer").hidden = false;
}

let followed = null; // the last live run shown
function follow(id) {
  followed = id;
  use([]);
  const source = new EventSource(`api/live?run=${encodeURIComponent(id)}`);
  const received = [];
  events = received;
  stream = source;
  lastEvent = performance.now();
  $("#source").textContent = "Source: Live";
  source.addEventListener("step", (message) => {
    lastEvent = performance.now();
    $("#offer").hidden = true;
    received.push(JSON.parse(message.data));
    if (received.at(-1).kind === "now" && received.at(-1).round) traced.add(roundKey(received.at(-1)));
    if (received.at(-1).kind === "run") focusOptions();
  });
  source.addEventListener("exit", (message) => {
    const { code } = JSON.parse(message.data);
    source.close();
    if (stream === source) stream = null; // what arrived keeps playing
    if (!received.length) narrate("The run ended without producing any events.");
    if (code !== 0) offer(`The live run stopped early (exit code ${code}).`);
    else if (received.some((e) => e.kind === "report")) goodRun = received;
  });
  source.onerror = () => { source.close(); if (stream === source) stream = null; offer("Lost the live connection."); };
  play();
}

async function goLive() {
  try {
    const { run: id } = await fetchJson("api/start", { method: "POST", headers: { "X-Helia": "1", "Content-Type": "application/json" }, body: JSON.stringify({ config: $("#configs").value }) });
    enterAgent();
    follow(id);
  } catch (error) { offer(`Could not start a live run: ${error.message}.`); }
}

/* ---------- agent view ---------- */
const wait = (ms) => new Promise((done) => setTimeout(done, still ? 0 : ms));

/** The cursor visibly operates a real control on the page. */
async function press(selector, label) {
  const node = $(selector), box = node.getBoundingClientRect();
  $("#cursor span").textContent = label;
  log(`click ${label}`);
  gsap.to("#cursor", { opacity: 1, x: box.left + box.width / 2, y: box.top + box.height / 2, duration: still ? 0 : 0.7, ease: "power2.inOut", overwrite: true });
  await wait(750);
  node.classList.add("aim");
  ripple(0);
  await wait(400);
  node.classList.remove("aim");
}

let flowHome = null, session = 0;
function enterAgent() {
  leaveAgent();
  closeStream();
  rewind();
  scrollTo(0, 0);
  agent = true;
  $("#log").replaceChildren();
  document.body.classList.add("agent");
  $("#hud").hidden = false;
  $("#hud > div").append($("#offer"));
  // The pipeline graph stays on screen while the camera moves over the page below it.
  flowHome = $(".flow").nextSibling;
  $("#rail").append($(".flow"));
  $("#rail").hidden = false;
  narrate("The agent is taking control of the window.");
}

async function agentView() {
  const mine = ++session, gone = () => !agent || mine !== session;
  const id = $("#runs").value, active = $("#runs").selectedOptions[0]?.textContent.includes("RUNNING NOW");
  if (active) followed = id; // now, not after the clicks below: catchLive would keep restarting them
  enterAgent();
  await press("#runs", `select run ${id}`);
  if (gone()) return;
  await press(active ? "#watch" : "#load", active ? "Watch" : "Load Run");
  if (gone()) return;
  let list = null;
  if (!active) {
    try {
      list = await fetchJson(`api/timeline?run=${encodeURIComponent(id)}`);
      if (!list.length) throw new Error("empty");
    } catch {
      list = emergency;
      log("run unreadable · using the bundled emergency replay");
    }
    if (gone()) return;
  }
  if (active) { follow(id); } else { use(list); }
  $("#focus").value = "|all"; // the entire run, every seed and arm
  if (!active) start();
}

const listRuns = (runs) => $("#runs").replaceChildren(...runs.map((r) => el("option", { value: r.id }, `${r.id} · ${r.backend} · ${r.active ? "RUNNING NOW" : r.status}`)));

/** Agent view may be opened before the run it should show has started: switch to it when it does. */
async function catchLive() {
  if (!agent || stream) return;
  const { runs } = await fetchJson("api/runs").catch(() => ({ runs: [] }));
  const live = runs.find((r) => r.active && r.id !== followed);
  if (!live || !agent || stream) return;
  listRuns(runs);
  $("#runs").value = live.id;
  agentView();
}

function leaveAgent() {
  if (!agent) return;
  agent = false;
  stop();
  tour.forEach(clearTimeout);
  document.body.classList.remove("agent");
  $("#hud").hidden = true;
  $("#pilot").before($("#offer"));
  $("#rail").hidden = true;
  if (flowHome) flowHome.parentNode.insertBefore($("#rail .flow"), flowHome);
  flowHome = null;
  gsap.killTweensOf("main");
  gsap.set("main", { clearProps: "transform" });
  gsap.set("#cursor", { opacity: 0 });
  $("#pause").textContent = "Resume";
}

async function boot() {
  graph();
  $("#load").addEventListener("click", () => load($("#runs").value, false));
  $("#watch").addEventListener("click", () => follow($("#runs").value));
  $("#agent").addEventListener("click", agentView);
  $("#agent-exit").addEventListener("click", leaveAgent);
  $("#agent-pause").addEventListener("click", () => { if (playing) { stop(); } else { play(); } $("#agent-pause").textContent = playing ? "Pause" : "Resume"; });
  addEventListener("keydown", (e) => { if (e.key === "Escape") leaveAgent(); });
  $("#replay").addEventListener("click", () => { closeStream(); if (events.length) start(); else load($("#runs").value, true); });
  $("#step").addEventListener("click", () => { stop(); next(); });
  $("#pause").addEventListener("click", () => { if (playing) { stop(); $("#pause").textContent = "Resume"; } else play(); });
  $("#focus").addEventListener("change", () => { if (!stream) start(); });
  $("#live-go").addEventListener("click", goLive);
  $("#source").addEventListener("click", () => (stream ? fallback() : goLive()));
  $("#emergency").addEventListener("click", () => { use(emergency); start(); });
  $("#offer button").addEventListener("click", fallback);
  // Docker jobs and model calls are often silent for a minute; a crash arrives as "exit" instead.
  setInterval(() => { if (stream && performance.now() - lastEvent > 120000 && $("#offer").hidden) offer("No new events for 2 minutes."); }, 1000);
  setInterval(catchLive, 2000);
  // Fetched up front so it still works if the server dies mid-demo.
  emergency = await fetchJson("emergency.json").catch(() => []);
  const { runs, configs } = await fetchJson("api/runs");
  listRuns(runs);
  $("#configs").replaceChildren(...configs.map((c) => el("option", { value: c }, c)));
  if (configs.includes("demo.yaml")) $("#configs").value = "demo.yaml";
  const best = runs.find((r) => r.status === "complete" && r.backend !== "fake") ?? runs.find((r) => r.status === "complete");
  const active = runs.find((r) => r.active);
  if (best) {
    $("#runs").value = best.id;
    goodRun = await fetchJson(`api/timeline?run=${best.id}`).catch(() => null);
  }
  if (active) {
    $("#runs").value = active.id;
    narrate(`${active.id} is running now. Press Agent view to follow it.`);
  }
  if (new URLSearchParams(location.search).has("agent")) agentView(); // from the dashboard link
}
boot().catch((error) => narrate(`Server unavailable (${error.message}). Press Emergency replay.`));
