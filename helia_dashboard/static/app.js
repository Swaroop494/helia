// Renders data.json. Text always goes through textContent: artifact contents are untrusted.
import {
  GLYPHS, drawGeometry, failureTimeline, showCracked, clearCracks, pipelineTimeline, intro,
} from "./motion.js";
import { creature } from "./art.js";

/* global gsap, Flip, ScrollTrigger */
const $ = (s, root = document) => root.querySelector(s);
const SVG = "http://www.w3.org/2000/svg";

function el(tag, attrs = {}, ...children) {
  const node = tag.startsWith("svg:") ? document.createElementNS(SVG, tag.slice(4)) : document.createElement(tag);
  for (const [k, v] of Object.entries(attrs)) if (v !== null && v !== undefined) node.setAttribute(k, v);
  node.append(...children.filter((c) => c !== null && c !== undefined));
  return node;
}

const show = (v) => (v === null || v === undefined ? "N/A"
  : typeof v === "number" ? String(Number(v.toFixed(4))) : String(v));
const tag = (name) => el("span", { class: `tag${name === "MISSING" ? " missing" : ""}` }, name);
const percent = (v) => (typeof v === "number" ? `${(v * 100).toFixed(1)}%` : "N/A");
const say = (text) => { $("#live").textContent = text; };
const STATE_WORD = { pending: "Waiting", active: "Running (replay)", done: "Done", failed: "Failed", missing: "Missing" };
const still = matchMedia("(prefers-reduced-motion: reduce)");

let data, timing, master, spans, wires = [], example = null, openStage = null, stepIndex = -1;

boot().catch((error) => {
  $("#loading").textContent = `Could not show data.json: ${error.message}. Rebuild with python -m helia_dashboard.`;
  console.error(error);
});

async function boot() {
  hero();
  addEventListener("scroll", () => { $("#tip").hidden = true; }, { passive: true });
  [data, timing] = await Promise.all(["data.json", "timing.json"].map(async (url) => {
    const response = await fetch(url);
    if (!response.ok) throw new Error(`${url} returned ${response.status}`);
    return response.json();
  }));
  if (data.banner) {
    $("#banner").textContent = data.banner;
    $("#banner").hidden = false;
    document.title = `${data.synthetic ? "SYNTHETIC" : "UNVERIFIED"} · ${document.title}`;
  }
  $("#run-facts").replaceChildren(...data.run.facts.map((f) =>
    el("div", {}, el("dt", {}, f.label), el("dd", {}, show(f.value), tag(f.tag)))));
  // Counts only: scores stay in the table, next to their intervals and warnings.
  const count = (name) => (data.split.length ? data.split.flatMap((s) => s.mutants).filter((m) => m.split === name).length : null);
  $("#stats").replaceChildren(...[["held out (all seeds)", count("heldout")], ["feedback (all seeds)", count("feedback")],
    ["seeds", data.split.length || null]].map(([label, value]) =>
    el("div", {}, el("dt", {}, label, tag(value === null ? "MISSING" : "RECORDED")), el("dd", {}, show(value)))));
  $("#loading").remove();
  for (const section of document.querySelectorAll("main section")) section.hidden = false;
  stagesView();
  consoleView();
  splitView();
  scoresView();
  chartsView();
  evidenceView();
  await document.fonts.ready;
  motion();
}

/* ---------- hero ---------- */

function hero() {
  const pet = creature($("#art"), still);
  $("#freeze").addEventListener("click", (event) => { event.target.textContent = pet.toggle() ? "Play creature" : "Pause creature"; });
  if (still.matches) return;
  const bubble = $("#say-bubble"), line = bubble.textContent;
  let n = 0;
  bubble.textContent = "";
  const typing = setInterval(() => {
    bubble.textContent = line.slice(0, ++n);
    if (n >= line.length) clearInterval(typing);
  }, 45);
  // cards lean towards the pointer
  if (!matchMedia("(hover: hover) and (pointer: fine)").matches) return;
  addEventListener("pointermove", (event) => {
    const card = event.target.closest?.("figure, .bay, .terminal");
    for (const old of document.querySelectorAll(".tilting")) if (old !== card) { old.classList.remove("tilting"); old.style.transform = ""; }
    if (!card || card.id === "terminal") return;
    const box = card.getBoundingClientRect();
    const x = (event.clientX - box.left) / box.width - 0.5, y = (event.clientY - box.top) / box.height - 0.5;
    card.classList.add("tilting");
    card.style.transform = `perspective(900px) rotateX(${-y * 6}deg) rotateY(${x * 6}deg)`;
  }, { passive: true });
}

/* ---------- pipeline ---------- */

function stagesView() {
  $("#stages").replaceChildren(...data.stages.map((stage, i) => {
    const art = el("svg:svg", { viewBox: "0 0 64 64", "aria-hidden": "true" },
      el("svg:rect", { class: "glow", x: 0, y: 0, width: 64, height: 64 }),
      el("svg:rect", { class: "disc", x: 5, y: 5, width: 54, height: 54 }),
      el("svg:rect", { class: "ring", x: 5, y: 5, width: 54, height: 54 }),
      el("svg:g", { transform: "translate(20 20)" }, el("svg:path", { class: "glyph", d: GLYPHS[stage.state] })));
    const button = el("button", { type: "button", "aria-expanded": "false", "aria-controls": "detail" },
      el("span", { class: "node", "data-flip-id": `node-${stage.id}` }, art),
      el("span", { class: "name" }, stage.title),
      el("span", { class: "state" }, STATE_WORD[stage.state]));
    button.addEventListener("click", (event) => toggleStage(i, event.detail > 0));
    return el("li", { class: "stage", "data-state": stage.state, "data-id": stage.id }, button);
  }));
  $("#detail-close").addEventListener("click", (event) => closeStage(event.detail > 0));
  document.addEventListener("keydown", (event) => { if (event.key === "Escape" && openStage !== null) closeStage(false); });
  const step = (delta) => {
    stepIndex = Math.min(data.stages.length - 1, Math.max(0, stepIndex + delta));
    openDetail(stepIndex, false);
    $("#prev").disabled = stepIndex === 0;
    $("#next").disabled = stepIndex === data.stages.length - 1;
    say(`Stage ${stepIndex + 1} of ${data.stages.length}: ${data.stages[stepIndex].title}, ${STATE_WORD[data.stages[stepIndex].state]}.`);
  };
  $("#prev").disabled = true;
  $("#prev").addEventListener("click", () => step(-1));
  $("#next").addEventListener("click", () => step(1));
}

function toggleStage(i, animate) {
  if (openStage === i) closeStage(animate);
  else openDetail(i, animate, true);
}

/** Move the node itself into the panel (shared element), Flip from where it was. */
function openDetail(i, animate, focus = false) {
  const stage = data.stages[i];
  const detail = $("#detail");
  master?.pause();
  if (master) paintStates(false);
  restoreNode(false);
  const item = document.querySelectorAll(".stage")[i];
  const node = $(".node", item);
  const move = animate && !still.matches;
  const state = move ? Flip.getState(node) : null;
  $("button", item).prepend(el("span", { class: "node-hole" }));
  $("button", item).setAttribute("aria-expanded", "true");
  $("#detail-slot").dataset.state = item.dataset.state;
  $("#detail-slot").append(node);
  $("#detail-title").textContent = stage.title;
  $("#detail-body").replaceChildren(
    el("p", {}, stage.blurb),
    el("dl", { class: "facts" }, ...stage.facts.map((f) => el("div", {},
      el("dt", {}, f.label, tag(f.tag)),
      el("dd", typeof f.value === "number" ? { "data-count": show(f.value), "data-value": f.value } : { class: "text" }, show(f.value)),
      el("small", {}, [f.note, `from ${f.source}`].filter(Boolean).join(" · "))))),
    ...stageProblems(stage));
  gsap.killTweensOf(detail);
  detail.hidden = false;
  gsap.set(detail, { clearProps: "opacity,transform" });
  openStage = i;
  stepIndex = i;
  if (move) {
    Flip.from(state, { duration: timing.ui.panel, ease: "inOut", scale: true });
    gsap.from(detail, { opacity: 0, y: -8, duration: timing.ui.panel, ease: "out" });
    detail.querySelectorAll("dd[data-value]").forEach((node) => countUp(node, (v) => String(Math.round(v)), Number.isInteger(Number(node.dataset.value))));
  }
  if (focus) {
    $("#detail-title").focus({ preventScroll: true });
    detail.scrollIntoView({ block: "nearest" });
  }
}

function stageProblems(stage) {
  return data.failures.filter((f) => f.stage === stage.id).map((f) => el("p", { class: "notice" },
    `${f.superseded ? "Earlier attempt (later completed): " : "Failed: "}${f.title}. ${f.lines[0] ?? ""} (${f.source})`));
}

function restoreNode(animate) {
  const node = $("#detail-slot .node");
  if (!node) return;
  const id = node.dataset.flipId.slice("node-".length);
  const item = $(`.stage[data-id="${id}"]`);
  const state = animate ? Flip.getState(node) : null;
  $(".node-hole", item)?.remove();
  $("button", item).prepend(node);
  $("button", item).setAttribute("aria-expanded", "false");
  if (state) Flip.from(state, { duration: timing.ui.panel, ease: "inOut", scale: true });
}

function closeStage(animate) {
  const detail = $("#detail");
  const index = openStage;
  const move = animate && !still.matches;
  restoreNode(move);
  openStage = null;
  document.querySelectorAll(".stage button")[index]?.focus({ preventScroll: true });
  if (move) gsap.to(detail, { opacity: 0, y: -6, duration: timing.ui.exit, ease: "out", onComplete: () => { detail.hidden = true; } });
  else detail.hidden = true;
}

/** Wires are measured from the nodes so one SVG serves both row and column layouts. */
function layoutWires() {
  const svg = $("#wires");
  const box = svg.getBoundingClientRect();
  const centres = [...document.querySelectorAll(".stage button > .node, .stage button > .node-hole")].map((n) => {
    // offsets, not client rects: transforms mid-animation must not move the wires
    let x = n.offsetWidth / 2, y = n.offsetHeight / 2;
    for (let e = n; e && e !== $("#schematic"); e = e.offsetParent) { x += e.offsetLeft ?? 0; y += e.offsetTop ?? 0; }
    return { x, y, r: n.offsetWidth / 2 };
  });
  svg.setAttribute("viewBox", `0 0 ${box.width} ${box.height}`);
  svg.replaceChildren();
  wires = centres.slice(1).map((b, i) => {
    const a = centres[i];
    const length = Math.hypot(b.x - a.x, b.y - a.y) || 1;
    const ux = (b.x - a.x) / length, uy = (b.y - a.y) / length;
    const from = { x: a.x + ux * a.r, y: a.y + uy * a.r }, to = { x: b.x - ux * b.r, y: b.y - uy * b.r };
    const d = `M${from.x} ${from.y}L${to.x} ${to.y}`;
    const path = el("svg:path", { class: "live", d });
    const pulse = el("svg:circle", { r: 6 });
    svg.append(el("svg:path", { class: "track", d }), path, pulse);
    return { path, pulse, from, to };
  });
}

let lastStates = "";
function paintStates(announce) {
  const time = master.time();
  const states = data.stages.map((stage, i) =>
    time >= spans[i][1] - 1e-3 ? stage.state : time > spans[i][0] ? (stage.state === "missing" ? "pending" : "active") : "pending");
  const key = states.join();
  if (key !== lastStates) {
    const before = lastStates.split(",");
    document.querySelectorAll(".stage").forEach((item, i) => {
      item.dataset.state = states[i];
      $(".state", item).textContent = STATE_WORD[states[i]];
      if (announce && states[i] !== before[i] && (states[i] === "done" || states[i] === "failed" || states[i] === "missing")) {
        say(`${data.stages[i].title}: ${STATE_WORD[states[i]]}.`);
      }
    });
    if (data.failure.mode === "recorded") {
      const i = data.stages.findIndex((s) => s.id === data.failure.stage);
      setBadge(states[i]);
    }
    lastStates = key;
  }
  if (document.activeElement !== $("#scrub")) $("#scrub").value = Math.round(master.progress() * 1000);
  $("#scrub").setAttribute("aria-valuetext", data.stages[Math.max(0, states.findLastIndex((s) => s !== "pending"))].title);
  $("#play").textContent = master.isActive() ? "Pause" : "Play";
}

function buildTimeline(progress) {
  // the timeline animates the nodes, so none may be away in the detail panel
  restoreNode(false);
  $("#detail").hidden = true;
  openStage = null;
  master?.kill();
  lastStates = "";
  clearCracks($("#terminal"));
  gsap.set(".node, .node svg, .glow, .ring, .glyph", { clearProps: "all" });
  layoutWires();
  const recorded = data.failure.mode === "recorded" && !example;
  ({ master, spans } = pipelineTimeline(
    timing.stage,
    data.stages.map((s) => ({ ...s, el: $(`.stage[data-id="${s.id}"]`) })),
    wires,
    recorded ? {
      stage: data.failure.stage,
      build: () => failureTimeline(timing.failure, $("#terminal"), () => announceFailure()),
    } : null));
  master.eventCallback("onUpdate", () => paintStates(master.isActive()));
  master.eventCallback("onComplete", () => { paintStates(true); $("#play").textContent = "Play"; });
  master.progress(progress);
  paintStates(false);
}

function motion() {
  const mm = gsap.matchMedia();
  mm.add("(prefers-reduced-motion: reduce)", () => {
    layoutWires();
    if (data.failure.mode === "recorded") { showCracked($("#terminal")); setBadge("failed"); announceFailure(); }
    const redraw = new ResizeObserver(layoutWires);
    redraw.observe($("#schematic"));
    return () => redraw.disconnect();
  });
  mm.add("(prefers-reduced-motion: no-preference)", () => {
    closeStage(false);
    buildTimeline(0);
    const opening = intro(timing.intro, $("#headline"), document.querySelectorAll(".stage"));
    const visible = new IntersectionObserver(([entry]) => {
      if (entry.isIntersecting) { visible.disconnect(); master.play(); }
    }, { rootMargin: "0px 0px -40% 0px" });
    opening.eventCallback("onComplete", () => { buildTimeline(0); visible.observe($("#schematic")); });
    // Any input skips the intro.
    const skip = () => { if (opening.progress() < 1) opening.progress(1); };
    for (const type of ["pointerdown", "keydown", "wheel"]) addEventListener(type, skip, { passive: true });
    let width = $("#schematic").clientWidth;
    const redraw = new ResizeObserver(() => {
      if ($("#schematic").clientWidth === width || opening.progress() < 1) return;
      width = $("#schematic").clientWidth;
      const progress = master.progress(), playing = master.isActive();
      buildTimeline(progress);
      if (playing) master.play();
    });
    redraw.observe($("#schematic"));
    revealOnScroll();
    return () => {
      redraw.disconnect();
      visible.disconnect();
      for (const type of ["pointerdown", "keydown", "wheel"]) removeEventListener(type, skip);
      master?.kill();
    };
  });
  $("#play").addEventListener("click", () => {
    if (master.isActive()) master.pause();
    else {
      if (openStage !== null) closeStage(false);
      if (master.progress() === 1) { clearCracks($("#terminal")); master.restart(); }
      else master.play();
    }
    paintStates(false);
  });
  $("#restart").addEventListener("click", () => { if (openStage !== null) closeStage(false); clearCracks($("#terminal")); master.restart(); paintStates(false); });
  $("#scrub").addEventListener("input", (event) => { master.pause().progress(event.target.value / 1000); paintStates(false); });
  addEventListener("beforeprint", () => {
    master?.pause().progress(1);
    gsap.set("main section", { clearProps: "opacity,transform" });
    document.querySelectorAll("[data-count]").forEach((n) => { gsap.killTweensOf(n); n.textContent = n.dataset.count; });
    gsap.set("figure .series", { drawSVG: "100%" });
    gsap.set("figure .mark", { opacity: 1 });
  });
}

/* ---------- console ---------- */

function setBadge(state) {
  const badge = $("#badge");
  const word = { example: "Example failure", failed: "Failed", done: "No failure recorded", missing: "Missing", pending: "Waiting", active: "Replaying" }[state];
  if (badge.dataset.state === state) return;
  badge.dataset.state = state;
  gsap.to("#badge-glyph", { morphSVG: GLYPHS[state === "example" ? "failed" : state], duration: still.matches ? 0 : timing.stage.morph, ease: "out", overwrite: true });
  badge.lastElementChild.textContent = word;
}

function announceFailure() {
  const scene = example ?? data.failure;
  setBadge(scene.mode === "example" ? "example" : "failed");
  $("#alert").textContent = `${scene.mode === "example" ? "Illustrative example, not from this run. " : ""}Test execution failed: ${scene.title}. ${scene.lines[0] ?? ""}`;
}

function terminalText(scene) {
  const execute = data.stages.find((s) => s.id === "execute");
  const lines = scene
    ? [
      scene.mode === "example" ? el("p", { class: "example" }, scene.label) : null,
      el("p", {}, el("strong", {}, scene.title)),
      ...scene.lines.map((line, i) => el("p", { class: i ? null : "fail-line" }, line)),
      scene.source ? el("p", { class: "src" }, `RECORDED · ${scene.source}`) : null,
    ]
    : [
      el("p", {}, "No execution failure is recorded in this run's artifacts."),
      ...execute.facts.map((f) => el("p", {}, `${f.label}: ${show(f.value)}  [${f.tag}]`)),
      el("p", { class: "src" }, "A test failing on a mutant is a kill, which is the goal, not a failure."),
    ];
  $("#term-text").replaceChildren(...lines.filter(Boolean));
}

function consoleView() {
  const terminal = $("#terminal");
  drawGeometry(terminal);
  const recorded = data.failure.mode === "recorded";
  terminalText(recorded ? data.failure : null);
  setBadge(data.stages.find((s) => s.id === "execute").state === "missing" ? "missing" : recorded ? "failed" : "done");
  $("#show-failure").hidden = recorded;
  $("#replay-failure").hidden = !recorded;
  let scene = null;
  const play = () => {
    if (master) { master.progress(1).pause(); paintStates(false); }
    scene?.kill();
    clearCracks(terminal);
    if (still.matches) { showCracked(terminal); announceFailure(); return; }
    setBadge("active");
    scene = failureTimeline(timing.failure, terminal, announceFailure);
  };
  $("#replay-failure").addEventListener("click", play);
  $("#show-failure").addEventListener("click", () => {
    if (example) {
      example = null;
      scene?.kill();
      clearCracks(terminal);
      terminalText(null);
      setBadge("done");
      $("#alert").textContent = "";
      $("#show-failure").textContent = "Show failure example";
      return;
    }
    example = data.failure;
    terminalText(example);
    $("#show-failure").textContent = "Close example";
    play();
  });
}

/* ---------- mutants, scores, charts ---------- */

function splitView() {
  if (!data.split.length) {
    $("#split").replaceChildren(el("p", { class: "notice" }, "MISSING: no readable seed-*/mutants.json in this run."));
    $("#arm-pick").parentElement.hidden = true;
    return;
  }
  const arms = [...new Set(data.split.flatMap((s) => s.scored_arms))];
  const pick = $("#arm-pick");
  pick.replaceChildren(...arms.map((a) => el("option", { value: a }, a)));
  pick.value = arms.includes("guided") ? "guided" : arms[0] ?? "";
  const paint = () => {
    $("#split").replaceChildren(...data.split.map((seed) => {
      const bay = (name, label) => {
        const mutants = seed.mutants.filter((m) => m.split === name);
        const scored = name === "heldout" && seed.scored_arms.includes(pick.value);
        const killed = mutants.filter((m) => m.killed_by.includes(pick.value)).length;
        const summary = `${label}: ${mutants.length}${scored ? `, ${killed} killed by ${pick.value}` : ""}`;
        return el("div", { class: `bay ${name}` }, el("p", {}, summary),
          el("ul", { class: "cells", "aria-hidden": "true" }, ...mutants.map((m) => el("li", {
            class: !scored ? "unscored" : m.killed_by.includes(pick.value) ? "killed" : null,
            title: `${m.id} · ${m.file}:${m.line} · ${m.operator}`,
          }))));
      };
      return el("div", { class: "seed" }, el("h3", {}, `Seed ${seed.seed}`),
        bay("feedback", "Feedback"), bay("heldout", "Held out"));
    }), el("p", { class: "fine" }, "RECORDED from seed-*/mutants.json and heldout-results.json."));
  };
  pick.addEventListener("change", paint);
  paint();
}

function scoresView() {
  if (!data.arms.length) {
    $("#score-body").replaceChildren(el("p", { class: "notice" }, "MISSING: arm-summary.json could not be read, so no scores are shown."));
    return;
  }
  const rows = data.arms.map((a) => {
    const score = typeof a.heldout_score === "number" ? a.heldout_score : null;
    const ci = Array.isArray(a.heldout_score_ci95) ? a.heldout_score_ci95 : null;
    const value = el("span", { class: "score", "aria-hidden": "true", "data-count": percent(score), "data-value": score }, percent(score));
    const gauge = el("div", { class: "gauge", "aria-hidden": "true" });
    if (score !== null) {
      const fill = el("i"); fill.style.transform = `scaleX(${score})`;
      gauge.append(fill);
      if (ci) { const w = el("b"); w.style.left = `${ci[0] * 100}%`; w.style.width = `${(ci[1] - ci[0]) * 100}%`; gauge.append(w); }
    }
    return el("tr", {},
      el("th", { scope: "row" }, a.arm),
      el("td", {}, value, el("span", { class: "sr" }, percent(score)), score === null ? tag("MISSING") : null),
      el("td", { class: "col-gauge" }, gauge),
      el("td", {}, ci ? `${percent(ci[0])} to ${percent(ci[1])}` : "N/A"),
      el("td", { class: "col-extra" }, show(a.seeds)),
      el("td", { class: "col-extra" }, percent(a.valid_test_rate)),
      el("td", { class: "col-extra" }, show(a.cost_per_killed_mutant)));
  });
  if (data.banner) {
    $("#takeaway").textContent = `${data.banner}. These numbers show that the pipeline works, not which approach is better.`;
    $("#takeaway").hidden = false;
  }
  $("#score-body").replaceChildren(el("p", { class: "narrow-note fine" }, "Seeds, valid-test rate and cost per kill are hidden on narrow screens; see arm-summary.json below."), el("div", { class: "table-wrap", tabindex: "0", role: "region", "aria-label": "Scores by arm" },
    el("table", {},
      el("caption", {}, "RECORDED from arm-summary.json. N/A marks an undefined or missing value; it is not zero."),
      el("thead", {}, el("tr", {}, ...["Arm", "Score", "0 to 100%, with interval", "95% interval", "Seeds", "Valid tests", "$ per kill"]
        .map((h, i) => el("th", { scope: "col", class: i === 2 ? "col-gauge" : i > 3 ? "col-extra" : null }, h)))),
      el("tbody", {}, ...rows))));
}

const SERIES = {
  guided: { color: "#0a0a0a", mark: "M-5 0a5 5 0 1 0 10 0a5 5 0 1 0-10 0Z" },
  "one-shot": { color: "#0b6e99", mark: "M-4.5-4.5h9v9h-9Z" },
  random: { color: "#8a4b00", mark: "M0-6L6 5H-6Z" },
  repo: { color: "#7a3b8f", mark: "M0-6L6 0L0 6L-6 0Z" },
  coverup: { color: "#1b7a3d", mark: "M-6-2H-2V-6H2V-2H6V2H2V6H-2V2H-6Z" },
};
const style = (arm) => SERIES[arm] ?? { color: "#4a4a4a", mark: SERIES.guided.mark };

function chartsView() {
  if (!data.curves.length) {
    $("#chart-body").replaceChildren(el("p", { class: "notice" }, "MISSING: metrics.csv could not be read, so no curve is drawn."));
  } else {
    const arms = Object.keys(data.curves[0].arms);
    const legend = el("ul", { class: "legend" }, ...arms.map((arm) => el("li", {},
      el("svg:svg", { viewBox: "-7 -7 14 14", "aria-hidden": "true" }, el("svg:path", { d: style(arm).mark, fill: style(arm).color })), arm)));
    $("#chart-body").replaceChildren(legend, el("div", { class: "charts" }, ...data.curves.map(chart)));
  }
  const svgOk = data.artifacts.find((a) => a.name === "learning-curves.svg").state === "ok";
  $("#chart-body").append(el("details", { class: "original" },
    el("summary", {}, "The run's own learning-curves.svg"),
    svgOk ? el("img", { src: "artifacts/learning-curves.svg", alt: "Learning curve figure saved by the run: feedback kills and coverage by round" })
      : el("p", { class: "notice" }, "MISSING: learning-curves.svg is not available.")));
}

function chart(series) {
  const W = 460, H = 260, L = 38, R = 12, T = 14, B = 34;
  const points = Object.values(series.arms).flat();
  const maxX = Math.max(1, ...points.map((p) => p[0])), peak = Math.max(1, ...points.map((p) => p[1])), maxY = peak > 1 ? 2 * Math.ceil(peak / 2) : 1;
  const x = (n) => L + (W - L - R) * (n / maxX), y = (v) => H - B - (H - T - B) * (v / maxY);
  const svg = el("svg:svg", { viewBox: `0 0 ${W} ${H}`, role: "group", "aria-label": `${series.label} by round` });
  for (const v of [0, maxY / 2, maxY]) {
    svg.append(el("svg:path", { class: "grid", d: `M${L} ${y(v)}H${W - R}` }),
      el("svg:text", { x: L - 6, y: y(v) + 4, "text-anchor": "end" }, show(v)));
  }
  for (let n = 0; n <= maxX; n += Math.max(1, Math.ceil(maxX / 8))) {
    svg.append(el("svg:text", { x: x(n), y: H - B + 16, "text-anchor": "middle" }, String(n)));
  }
  svg.append(el("svg:text", { x: (L + W - R) / 2, y: H - 3, "text-anchor": "middle" }, "round"));
  // guided is drawn last so the method under test stays on top where lines coincide
  const ordered = Object.entries(series.arms).sort(([a]) => (a === "guided" ? 1 : -1));
  for (const [arm, line] of ordered) {
    svg.append(el("svg:path", { class: "series", stroke: style(arm).color, d: `M${line.map(([n, v]) => `${x(n)} ${y(v)}`).join("L")}` }));
    for (const [n, v] of line) svg.append(el("svg:path", { class: "mark", d: style(arm).mark, fill: style(arm).color, transform: `translate(${x(n)} ${y(v)})` }));
  }
  const rounds = [...new Set(points.map((p) => p[0]))].sort((a, b) => a - b);
  const column = (W - L - R) / maxX;
  for (const n of rounds) {
    const text = [`Round ${n}`, ...Object.entries(series.arms).map(([arm, line]) => {
      const point = line.find((p) => p[0] === n);
      return `${arm}: ${point ? show(point[1]) : "no value"}`;
    })].join("\n");
    const hit = el("svg:rect", { class: "hit", x: x(n) - column / 2, y: T, width: column, height: H - T - B, tabindex: 0, role: "img", "aria-label": text.replaceAll("\n", ", ") });
    const open = () => {
      const tip = $("#tip"), box = hit.getBoundingClientRect();
      tip.textContent = text;
      tip.hidden = false;
      tip.style.left = `${Math.max(8, Math.min(innerWidth - tip.offsetWidth - 8, box.right))}px`;
      tip.style.top = `${Math.max(48, box.top)}px`;
    };
    const close = () => { $("#tip").hidden = true; };
    hit.addEventListener("pointerenter", open);
    hit.addEventListener("focus", open);
    hit.addEventListener("pointerleave", close);
    hit.addEventListener("blur", close);
    svg.append(hit);
  }
  const short = Object.entries(series.arms).filter(([, line]) => line.at(-1)[0] < maxX)
    .map(([arm, line]) => `${arm} ends at round ${line.at(-1)[0]}`);
  const note = ["Lines that coincide are drawn on top of each other.", short.join(", ")].filter(Boolean).join(" ");
  return el("figure", {}, el("figcaption", {}, series.label), svg, el("p", { class: "fine" }, note));
}

/** Ends on the recorded string exactly; non-integers are shown as is. */
function countUp(node, format, animate = true) {
  if (!animate) return;
  const counter = { v: 0 };
  gsap.to(counter, {
    v: Number(node.dataset.value), duration: timing.ui.count, ease: "out",
    onUpdate: () => { node.textContent = format(counter.v); },
    onComplete: () => { node.textContent = node.dataset.count; },
  });
}

function revealOnScroll() {
  gsap.utils.toArray("main section:not(#pipeline)").forEach((section) => gsap.from(section, {
    opacity: 0, y: 80, rotationX: -14, transformPerspective: 900, transformOrigin: "50% 0%", duration: 0.7, ease: "out",
    clearProps: "opacity,transform", scrollTrigger: { trigger: section, start: "top 90%", once: true },
  }));
  document.querySelectorAll("figure").forEach((figure) => {
    const draw = gsap.timeline({ paused: true })
      .fromTo(figure.querySelectorAll(".series"), { drawSVG: "0%" }, { drawSVG: "100%", ease: "none" })
      .fromTo(figure.querySelectorAll(".mark"), { opacity: 0 }, { opacity: 1, stagger: { amount: 0.4 }, duration: 0.1 }, 0);
    ScrollTrigger.create({
      trigger: figure, start: "clamp(top 95%)", end: "clamp(top 65%)",
      onUpdate: (self) => draw.progress(Math.max(draw.progress(), self.progress)),
    });
  });
  const once = (target, run) => new IntersectionObserver((entries, observer) => {
    if (entries.some((e) => e.isIntersecting)) { observer.disconnect(); run(); }
  }, { threshold: 0.2 }).observe(target);
  once($("#scores"), () => {
    document.querySelectorAll(".score[data-value]").forEach((node) => countUp(node, percent));
  });
  once($("#artifact-list"), () => gsap.from("#artifact-list li", { opacity: 0, y: 10, duration: timing.ui.panel, ease: "out", stagger: timing.ui.cardStagger }));
}

/* ---------- evidence ---------- */

function evidenceView() {
  $("#artifact-list").replaceChildren(...data.artifacts.map((a) => el("li", {},
    a.state === "ok"
      ? el("a", { href: `artifacts/${a.name}`, target: "_blank", rel: "noopener" }, a.name)
      : el("span", { class: "bad" }, a.state === "missing" ? `${a.name}: not found in the run folder.`
        : `${a.name}: could not be read (${a.detail}). Fix or regenerate it, then rebuild.`),
    tag(a.state === "ok" ? "RECORDED" : "MISSING"))));
  const body = $("#evidence-body");
  const other = data.problems.filter((p) => !data.artifacts.some((a) => a.name === p.file));
  if (other.length) {
    body.append(el("div", { class: "notice" }, el("strong", {}, "Other files that could not be used"),
      el("ul", {}, ...other.map((p) => el("li", {}, `${p.file}: ${p.state} ${p.detail}`)))));
  }
  body.append(el("h3", {}, "Hypothesis verdicts"));
  body.append(data.hypotheses.length
    ? el("div", { class: "table-wrap" }, el("table", {}, el("caption", {}, "RECORDED from hypotheses.json."),
      el("thead", {}, el("tr", {}, ...["Comparison", "Verdict", "Paired seeds"].map((h) => el("th", { scope: "col" }, h)))),
      el("tbody", {}, ...data.hypotheses.map((h) => el("tr", {}, el("th", { scope: "row" }, h.name), el("td", {}, show(h.verdict)), el("td", {}, show(h.n)))))))
    : el("p", { class: "notice" }, "MISSING: hypotheses.json."));
  if (data.rejected.length) {
    body.append(el("details", {}, el("summary", {}, `${data.rejected.length} rejected generation rounds (validation, not execution failures)`),
      el("ul", {}, ...data.rejected.map((r) => el("li", {}, r)))));
  }
  if (data.metrics) {
    const columns = Object.keys(data.metrics[0]);
    body.append(el("details", {}, el("summary", {}, `All ${data.metrics.length} rows of metrics.csv`),
      el("div", { class: "table-wrap", tabindex: "0", role: "region", "aria-label": "metrics.csv" },
        el("table", {}, el("caption", {}, "RECORDED. Empty cells in the file are shown as N/A."),
          el("thead", {}, el("tr", {}, ...columns.map((c) => el("th", { scope: "col" }, c)))),
          el("tbody", {}, ...data.metrics.map((row) => el("tr", {}, ...columns.map((c) => el("td", {}, row[c] === "" ? "N/A" : row[c])))))))));
  }
}
