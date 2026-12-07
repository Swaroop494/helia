// The hero creature: ellipsoids ray-cast one scan line at a time, so it is truly 3D yet drawn as stripes.
const W = 900, H = 720, ROW = 7, STEP = 4;
// [x, y, z, rx, ry, rz, tone]  tone: 0 pale fur, 1 solid ink
const BODY = [
  [0, 55, 0, 175, 145, 130, 0], [0, -85, 35, 150, 125, 120, 0],
  [-95, -195, 25, 38, 62, 28, 0.35], [95, -195, 25, 38, 62, 28, 0.35],
  [-105, 190, 55, 48, 66, 55, 0.2], [105, 190, 55, 48, 66, 55, 0.2], [-100, 185, -70, 44, 62, 48, 0.2], [100, 185, -70, 44, 62, 48, 0.2],
  [0, -55, 150, 20, 13, 16, 1],
  [175, 30, -70, 55, 34, 34, 0.15], [230, -20, -85, 34, 55, 30, 0.15],
];
const EYES = [[-58, -100, 143, 28, 36, 22, 1], [58, -100, 143, 28, 36, 22, 1]];

export function creature(canvas, still) {
  const g = canvas.getContext("2d");
  let yaw = -0.35, aim = -0.35, frame = 0, running = false, paused = false, seen = true;

  const draw = (t) => {
    const bob = Math.sin(t * 1.8) * 8, blink = t % 4 > 3.85 ? 0.12 : 1;
    const parts = BODY.concat(EYES.map(([x, y, z, rx, ry, rz, tone]) => [x, y, z, rx, ry * blink, rz, tone]));
    const cos = Math.cos(yaw), sin = Math.sin(yaw);
    g.clearRect(0, 0, W, H);
    g.fillStyle = "#0a0a0a";
    for (let i = 0; i < 70; i++) { // streaks blowing off to the right
      const y = 40 + i * 9, lead = ((i * 137 + t * (90 + (i % 5) * 35)) % 520);
      g.fillRect(430 + lead, y, Math.min(W - 430 - lead, 60 + ((i * 53) % 190)), i % 4 ? 1 : 2.5);
    }
    g.beginPath(); // one fill for the whole creature keeps it smooth
    for (let sy = ROW; sy < H; sy += ROW) {
      const y = sy - H / 2 - bob, glitch = Math.sin(sy * 0.9 + t * 3) * 2.5;
      const row = parts.filter((p) => Math.abs(y - p[1]) < p[4]);
      if (!row.length) continue;
      for (let sx = 120; sx < W - 120; sx += STEP) {
        const x = sx - W / 2 + 40 + glitch;
        // ray towards -z in view space, turned into model space
        const ox = x * cos - 600 * sin, oz = x * sin + 600 * cos, dx = sin, dz = -cos;
        let near = Infinity, hit, nx, ny, nz;
        for (const p of row) {
          const [cx, cy, cz, rx, ry, rz] = p;
          const a = (ox - cx) / rx, b = (y - cy) / ry, c = (oz - cz) / rz, u = dx / rx, w = dz / rz;
          const A = u * u + w * w, B = a * u + c * w, D = B * B - A * (a * a + b * b + c * c - 1);
          if (D < 0) continue;
          const d = (-B - Math.sqrt(D)) / A;
          if (d < near) { near = d; hit = p; nx = (a + u * d) / rx; ny = b / ry; nz = (c + w * d) / rz; }
        }
        if (!hit) continue;
        const vx = nx * cos + nz * sin, vz = -nx * sin + nz * cos, len = Math.hypot(nx, ny, nz);
        const light = Math.max(0, (-0.5 * vx - 0.6 * ny + 0.62 * vz) / len);
        const ink = hit[6] === 1 ? 1 : Math.min(1, 0.02 + hit[6] * 0.2 + (1 - light) ** 1.6 * 0.7);
        g.rect(sx, sy, STEP + 0.5, 0.8 + ink * (ROW - 1.8));
      }
    }
    g.fill();
    for (const [x, y, z] of EYES) { // a glint, only while the eye is open and facing us
      if (blink < 1) break;
      const front = z + 22;
      g.clearRect(W / 2 - 40 + x * cos + front * sin - 4, H / 2 + bob + y - 20, 12, 12);
    }
  };

  const loop = (ms) => {
    yaw += (aim + Math.sin(ms / 2600) * 0.18 - yaw) * 0.06;
    draw(ms / 1000);
    frame = requestAnimationFrame(loop);
  };
  const sync = () => {
    const should = !still.matches && !paused && seen;
    if (should === running) return;
    running = should;
    if (should) frame = requestAnimationFrame(loop);
    else cancelAnimationFrame(frame);
  };
  draw(0);
  sync();
  still.addEventListener("change", sync);
  new IntersectionObserver(([e]) => { seen = e.isIntersecting; sync(); }).observe(canvas);
  addEventListener("pointermove", (e) => { aim = (e.clientX / innerWidth - 0.6) * 1.4; }, { passive: true });
  return { toggle() { paused = !paused; sync(); return paused; } };
}
