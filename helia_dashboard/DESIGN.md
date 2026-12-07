# Design

An enamelled bench instrument, read in a lit seminar room. The pipeline is a schematic; the
held-out mutants run in a hatched, sealed lane beside it.

- **Colour:** casing `#e4ebe9`, face `#f7faf9`, ink `#14201e`, signal `#ffc21a` (live or example),
  fault `#a81f17` (recorded failure only). Light theme only.
- **Type:** Archivo variable, widened for headings; system monospace for console text and file names.
- **Hatching** means sealed. Do not use it as decoration.
- **State** is shown by glyph and word, never colour alone.
- **Motion:** ease-out `0.23,1,0.32,1`; UI under 300ms; theatrics only on the pipeline and failure.
  Timings live in `static/timing.json`. Keyboard actions do not animate.
