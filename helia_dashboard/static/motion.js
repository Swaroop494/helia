// GSAP choreography. All timings come from timing.json, all geometry is fixed: replays are identical.
/* global gsap, CustomEase, DrawSVGPlugin, MorphSVGPlugin, Flip, ScrollTrigger, SplitText */
gsap.registerPlugin(CustomEase, DrawSVGPlugin, MorphSVGPlugin, Flip, ScrollTrigger, SplitText);
CustomEase.create("out", "0.23, 1, 0.32, 1");
CustomEase.create("inOut", "0.77, 0, 0.175, 1");

export const GLYPHS = {
  pending: "M12 8L16 12L12 16L8 12Z",
  active: "M8 5L19 12L8 19L8 12Z",
  done: "M4 12.5L7 9.5L10 12.5L17 5.5L20 8.5L10 18.5Z",
  failed: "M7 4L12 9L17 4L20 7L15 12L20 17L17 20L12 15L7 20L4 17L9 12L4 7Z",
  missing: "M5 10.5L19 10.5L19 13.5L5 13.5Z",
};

// Impact point (150,118) in the 600x240 terminal viewBox.
const CRACKS = [
  "M150 118L176 96L171 78L205 52L214 22L236 -4",
  "M150 118L188 122L214 108L262 116L297 94L352 99L398 70L470 66L540 38L604 40",
  "M150 118L171 141L208 148L224 176L268 189L284 222L318 244",
  "M150 118L134 148L141 172L116 205L122 244",
  "M150 118L116 126L92 112L51 124L30 108L-4 112",
  "M150 118L131 92L138 66L112 40L116 -4",
  "M214 108L229 71L262 58",
  "M268 189L330 172L372 188L440 176",
  "M92 112L78 82L38 66",
];
const SHARDS = [
  "150,118 205,52 262,116", "262,116 398,70 352,160", "150,118 262,116 224,176",
  "224,176 352,160 318,240", "116,205 150,118 224,176", "51,124 150,118 116,205",
  "51,124 112,40 150,118", "112,40 205,52 150,118", "398,70 540,38 470,150",
  "352,160 470,150 440,240",
];

const svg = (tag, attrs) => {
  const el = document.createElementNS("http://www.w3.org/2000/svg", tag);
  for (const [k, v] of Object.entries(attrs)) el.setAttribute(k, v);
  return el;
};

export function drawGeometry(terminal) {
  terminal.querySelector(".cracks").replaceChildren(...CRACKS.map((d) => svg("path", { d })));
  terminal.querySelector(".shards").replaceChildren(...SHARDS.map((points) => svg("polygon", { points })));
}

/** Shake, flash, cracks, shards. The text layer sits above all of it and never moves out of view. */
export function failureTimeline(t, terminal, onFailed) {
  const cracks = terminal.querySelectorAll(".cracks path");
  const shards = terminal.querySelectorAll(".shards polygon");
  const flash = terminal.querySelector(".flash");
  const tl = gsap.timeline();
  tl.fromTo(terminal, { x: 0 }, {
    keyframes: { x: [0, -9, 8, -6, 4, -2, 0] }, duration: t.shake, ease: "none", immediateRender: false,
  }, 0)
    .fromTo(flash, { opacity: 0 }, { keyframes: { opacity: [0, 0.55, 0] }, duration: t.flash, immediateRender: false }, 0)
    .fromTo(cracks, { opacity: 1, drawSVG: "0%" }, {
      opacity: 1, drawSVG: "100%", duration: t.crack, ease: "out", stagger: t.crackStagger, immediateRender: false,
    }, t.flash / 2)
    .fromTo(shards, { opacity: 0, y: 0, rotation: 0 }, {
      keyframes: { "20%": { opacity: 0.85 }, "100%": { opacity: 0 } },
      y: (i) => 90 + (i % 4) * 28, rotation: (i) => (i % 2 ? 1 : -1) * (8 + (i % 3) * 7),
      transformOrigin: "50% 50%", duration: t.shard, ease: "power2.in", stagger: t.shardStagger, immediateRender: false,
    }, t.crack)
    .to(cracks, { opacity: 0.4, duration: 0.2 })
    .call(onFailed, [], t.shake);
  return tl;
}

/** Static version for reduced motion and print. */
export function showCracked(terminal) {
  gsap.set(terminal.querySelectorAll(".cracks path"), { opacity: 0.5, drawSVG: "100%" });
}
export function clearCracks(terminal) {
  gsap.set(terminal.querySelectorAll(".cracks path, .shards polygon, .flash"), { opacity: 0 });
  gsap.set(terminal, { x: 0 });
}

/**
 * One master timeline of per-stage child timelines.
 * Returns the timeline and each stage's [start, end] so state can be derived from the playhead.
 */
export function pipelineTimeline(t, stages, wires, extra) {
  const master = gsap.timeline({ paused: true });
  const spans = [];
  stages.forEach((stage, i) => {
    const child = gsap.timeline();
    const glyph = stage.el.querySelector(".glyph");
    const ring = stage.el.querySelector(".ring");
    const glow = stage.el.querySelector(".glow");
    const art = stage.el.querySelector(".node svg");
    gsap.set(glyph, { attr: { d: GLYPHS.pending } });
    gsap.set(ring, { drawSVG: "0%" });
    const wire = wires[i - 1];
    if (wire) {
      gsap.set(wire.path, { drawSVG: "0%" });
      child.to(wire.path, { drawSVG: "100%", duration: t.connector, ease: "inOut" }, 0)
        .fromTo(wire.pulse, { x: wire.from.x, y: wire.from.y, opacity: 1 },
          { x: wire.to.x, y: wire.to.y, duration: t.connector, ease: "inOut", immediateRender: false }, 0)
        .set(wire.pulse, { opacity: 0 }, t.connector);
    }
    const start = wire ? t.connector : 0;
    // A missing stage never pretends to run: no glow, no ring, straight to its dash.
    if (stage.state === "missing") {
      child.to(glyph, { morphSVG: GLYPHS.missing, duration: t.morph, ease: "out" }, start);
    } else {
      child.to(glyph, { morphSVG: GLYPHS.active, duration: t.morph, ease: "out" }, start)
        .fromTo(glow, { opacity: 0, scale: 0.9 },
          { opacity: 0.75, scale: 1.18, transformOrigin: "50% 50%", duration: t.morph, ease: "out", immediateRender: false }, start)
        .to(ring, { drawSVG: "100%", duration: t.ring, ease: "none" }, start)
        .to(glyph, { morphSVG: GLYPHS[stage.state], duration: t.morph, ease: "out" }, start + t.ring)
        .to(glow, { opacity: 0, duration: t.settle }, start + t.ring)
        .fromTo(art, { scale: 0.92 }, { scale: 1, duration: t.settle, ease: "back.out(2)", immediateRender: false }, start + t.ring);
      if (stage.state === "failed" && extra?.stage === stage.id) child.add(extra.build(), start + t.ring);
    }
    const at = master.duration() + (i ? t.gap : 0);
    master.add(child, at);
    spans.push([at + start, at + start + (stage.state === "missing" ? t.morph : t.ring + t.morph)]);
  });
  // Render once through so every tween records its start values in playing order.
  master.progress(1, true).progress(0, true);
  return { master, spans };
}

export function intro(t, headline, nodes) {
  gsap.from("#art", { opacity: 0, scale: 0.85, rotationY: -40, transformPerspective: 900, duration: t.word * 2, ease: "out" });
  const split = SplitText.create(headline, { type: "words" });
  const tl = gsap.timeline({ onComplete: () => split.revert() });
  tl.from(split.words, { yPercent: 60, opacity: 0, duration: t.word, ease: "out", stagger: t.wordStagger })
    .from(nodes, { y: 14, scale: 0.9, opacity: 0, duration: t.node, ease: "out", stagger: t.nodeStagger }, t.nodesAt);
  return tl;
}
