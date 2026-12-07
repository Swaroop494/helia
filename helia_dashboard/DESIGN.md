# Design

A monochrome pixel pet: pale paper, black ink, pixel headings, mono text, hard offset shadows.
The hero creature (`static/art.js`) is 3D geometry drawn as horizontal scan lines.

- **Colour:** ground `#e9e9e9`, face `#f4f4f4`, ink `#0a0a0a`, fault `#a81f17` (recorded failure only).
- **Type:** Pixelify Sans for headings and figures; system monospace for everything else.
- **Diagonal hatching** means sealed. Horizontal scan lines belong to the creature.
- **Ambient motion** has a pause button, stops off screen and under reduced motion.
- **Hero figures** are counts read from the run. No scores or claims in the hero.
- **State** is shown by glyph and word, never colour alone.
- **Motion:** ease-out `0.23,1,0.32,1`; UI under 300ms; theatrics only on the pipeline and failure.
  Timings live in `static/timing.json`. Keyboard actions do not animate.
