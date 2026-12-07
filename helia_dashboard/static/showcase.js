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
  svg.append(el("svg:circle", { id: "packet", r: 8, cx: at.index[0], cy: at.index[1] - 30 }));
}
function light(stage) {
  for (const [id] of NODES) $(`#n-${id}`).classList.toggle("on", id === stage);
  $("#graph .loop").classList.toggle("on", stage === "reward" || stage === "update");
  gsap.to("#packet", { attr: { cx: at[stage][0], cy: at[stage][1] - 30 }, duration: still ? 0 : 0.4, ease: "power2.inOut" });
}

/* ---------- scenes ---------- */
let run = {}, regions = [], mutants = [];

/** Ghost cursor glides to the target; the working panel gets a short zoom. */
function camera(panel, target) {
  for (const p of document.querySelectorAll(".grid figure")) p.classList.toggle("active", p.id === panel);
  const node = target ?? $(`#${panel}`);
  node.scrollIntoView({ block: "nearest" });
  const box = node.getBoundingClientRect();
  gsap.to("#cursor", { opacity: 1, x: box.left + scrollX + Math.min(60, box.width / 2), y: box.top + scrollY + box.height / 2, duration: still ? 0 : 0.5, ease: "power2.inOut" });
  if (!still) gsap.fromTo(`#${panel}`, { scale: 1.025 }, { scale: 1, duration: 0.5 });
}

function showRegion(id, mutantLine) {
  const region = regions.find((r) => r.id === id) ?? regions[0];
  if (!region) return null;
  $("#where").textContent = `${region.file} lines ${region.line}–${region.end_line} · RECORDED from index.json`;
  $("#code").replaceChildren(...String(region.source ?? "").split("\n").map((text, i) => {
    const n = region.line + i;
    const here = mutants.filter((m) => m.file === region.file && m.line === n).length;
    return el("span", { class: n === mutantLine ? "target" : null }, `${String(n).padStart(4)}  ${text}${here ? `   ◆ ${here} mutant(s)` : ""}`);
  }));
  return $("#code .target") ?? $("#code");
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

function ucb({ counts, rewards }) {
  const n = Object.values(counts).reduce((a, b) => a + b, 0);
  // Same formula as helia.policy.Policy.choose.
  const score = (c) => (counts[c] ? rewards[c] / counts[c] + Math.sqrt(2 * Math.log(n) / counts[c]) : null);
  meters("#ucb", Object.keys(counts).map((c) => [c, score(c), counts[c] ? num(score(c)) : "untried"]));
}

let typing = 0;
function type(node, text) {
  clearInterval(typing);
  if (still) { node.textContent = text; return; }
  let n = 0;
  const each = Math.max(1, Math.ceil(text.length / (50 / speed())));
  typing = setInterval(() => {
    node.textContent = text.slice(0, (n += each));
    if (n >= text.length) clearInterval(typing);
  }, 30);
}

function sandbox(d) {
  const docker = run.backend === "docker";
  // Flags mirror helia.executor.DockerExecutor.
  $("#limits").replaceChildren(...(docker ? ["non-root (65534)", "network: none", "read-only root", "memory limit", "1 CPU", "128 pids"]
    : ["FakeExecutor (no Docker ran)"]).map((t) => el("li", {}, t)));
  const box = docker ? "container" : "fake executor";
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
  $("#cursor").style.opacity = 0;
  $("#p-results").scrollIntoView({ behavior: still ? "auto" : "smooth" });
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
    meters("#priorities", Object.entries(e.data.priorities).map(([k, v]) => [k, v, num(v)]));
    camera("p-code", showRegion(e.data.region));
    return `Round ${e.round}: ${e.data.random ? "picked at random" : "the policy picked"} ${e.data.region}, looking for ${e.data.category} bugs.`;
  }],
  generate: [1900, (e) => {
    camera("p-test");
    type($("#test"), e.data.code ?? "The test source for this round cannot be identified from the saved files.");
    return "The model writes a pytest test for that region.";
  }],
  validate: [1900, (e) => {
    sandbox(e.data);
    camera("p-sandbox");
    return e.data.outcome === "accepted" ? "The test passes on the original code every time, so it is accepted." : `Test not accepted: ${e.data.reason}`;
  }],
  score: [1900, (e) => {
    const first = mutants.find((m) => m.id === e.data.new[0]);
    if (first) showRegion(first.region, first.line);
    kill(e.data.killed);
    camera("p-code", first ? $("#code .target") ?? $("#feedback") : $("#feedback"));
    $("#mutant-note").textContent = first ? `Killed: ${first.operator} at ${first.file}:${first.line}` : "";
    return `${e.data.killed.length} feedback mutant(s) killed after this round, ${e.data.new.length} newly shown.`;
  }],
  reward: [1200, (e) => { camera("p-policy"); return `Reward ${num(e.data.reward)} for the "${e.data.category}" choice.`; }],
  policy: [1500, (e) => { ucb(e.data); camera("p-policy"); return "The policy updates its scores and goes round the loop again."; }],
  heldout: [1900, (e) => {
    for (const li of document.querySelectorAll("#held li")) li.className = e.data.killed.includes(li.dataset.id) ? "killed" : "";
    camera("p-code", $("#held"));
    return `Seal opened for "${e.arm}": ${e.data.killed.length} of ${e.data.total} held-out mutants killed.`;
  }],
  arm_done: [800, (e) => `Arm "${e.arm}" finished.`],
  failed: [1900, (e) => `Run stopped: ${e.data.type}: ${e.data.message}`],
  report: [1900, (e) => { results(e.data); return "Report written: compare the arms below."; }],
};

/* ---------- player ---------- */
let events = [], cursor = 0, playing = false, timer = 0, stream = null, lastEvent = 0, goodRun = null, bar = null, emergency = [];
const narrate = (t) => { $("#narration").textContent = t; };

function wanted(e) {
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
  narrate(render(e));
  const ms = base / speed();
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
  cursor = 0;
  regions = [];
  mutants = [];
  widths.clear();
  clearInterval(typing);
  $("#p-results").hidden = true;
  for (const id of ["#code", "#test", "#life", "#ucb", "#priorities", "#feedback", "#held", "#limits", "#where", "#mutant-note"]) $(id).replaceChildren();
}

function focusOptions() {
  const info = events.find((e) => e.kind === "run")?.data;
  if (!info) return;
  const kept = $("#focus").value;
  const arm = info.arms.includes("guided") ? "guided" : info.arms[0];
  $("#focus").replaceChildren(...info.seeds.flatMap((s) => info.arms.map((a) => el("option", { value: `${s}|${a}` }, `${a}, seed ${s}`))),
    el("option", { value: "|all" }, "everything"));
  $("#focus").value = [...$("#focus").options].some((o) => o.value === kept) ? kept : `${info.seeds[0]}|${arm}`;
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

async function goLive() {
  try {
    const { run: id } = await fetchJson("api/start", { method: "POST", headers: { "X-Helia": "1", "Content-Type": "application/json" }, body: JSON.stringify({ config: $("#configs").value }) });
    use([]);
    const source = new EventSource(`api/live?run=${id}`);
    const received = [];
    events = received;
    stream = source;
    lastEvent = performance.now();
    $("#source").textContent = "Source: Live";
    source.addEventListener("step", (message) => {
      lastEvent = performance.now();
      $("#offer").hidden = true;
      received.push(JSON.parse(message.data));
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
  } catch (error) { offer(`Could not start a live run: ${error.message}.`); }
}

async function boot() {
  graph();
  $("#load").addEventListener("click", () => load($("#runs").value, false));
  $("#replay").addEventListener("click", () => { closeStream(); if (events.length) start(); else load($("#runs").value, true); });
  $("#step").addEventListener("click", () => { stop(); next(); });
  $("#pause").addEventListener("click", () => { if (playing) { stop(); $("#pause").textContent = "Resume"; } else play(); });
  $("#focus").addEventListener("change", () => { if (!stream) start(); });
  $("#live-go").addEventListener("click", goLive);
  $("#source").addEventListener("click", () => (stream ? fallback() : goLive()));
  $("#emergency").addEventListener("click", () => { use(emergency); start(); });
  $("#offer button").addEventListener("click", fallback);
  setInterval(() => { if (stream && performance.now() - lastEvent > 5000 && $("#offer").hidden) offer("No new events for 5 seconds."); }, 1000);
  // Fetched up front so it still works if the server dies mid-demo.
  emergency = await fetchJson("emergency.json").catch(() => []);
  const { runs, configs } = await fetchJson("api/runs");
  $("#runs").replaceChildren(...runs.map((r) => el("option", { value: r.id }, `${r.id} · ${r.backend} · ${r.status}`)));
  $("#configs").replaceChildren(...configs.map((c) => el("option", { value: c }, c)));
  if (configs.includes("demo.yaml")) $("#configs").value = "demo.yaml";
  const best = runs.find((r) => r.status === "complete");
  if (best) {
    $("#runs").value = best.id;
    goodRun = await fetchJson(`api/timeline?run=${best.id}`).catch(() => null);
  }
}
boot().catch((error) => narrate(`Server unavailable (${error.message}). Press Emergency replay.`));
