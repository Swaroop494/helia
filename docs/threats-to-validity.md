# Threats to validity

Written before any measured result; update with the campaign numbers.

**Internal**
- Equivalent mutants are not removed, which depresses every arm's score. The effect is shared,
  but it shrinks differences.
- Held-out mutants are sampled from the same targets and seeds as feedback mutants (disjoint
  split, shared code). Scores generalize to unseen mutants of these repositories only.
- `one-shot` and `random` draw identical region and category sequences per seed on purpose.
  H4 therefore isolates feedback-driven choice, not randomness itself.
- The bandit shares category statistics across regions and gets at most 5 learned choices in
  10 rounds; the UCB bonus is not scaled to reward size. A null H4 may mean too little signal.
- Cache keys include seed and round but not arm, so identical prompts are paired across arms.
  Model sampling remains the provider's, and live runs are not bit-reproducible.
- Prompt budget cuts the repository map first and a large tabulate region still loses examples.

**External**
- Three small pure-Python libraries; results need not carry to larger or compiled code.
- `claude-opus-5-5` only, with refusals counted as rejected rounds. CoverUp runs a pinned
  version under an operator-enforced cap that the provider may not check.
- Target suites already pass and mutants are Cosmic Ray's default operators.

**Statistical**
- Ten seeds per target; bootstrap intervals over seeds are coarse. Seeds share a mutant pool.
- Seven hypotheses per family are Holm-corrected; per-repository tables are exploratory.
- Pooled differences average repositories within a seed; repositories differ in baseline scores.
- Timeouts and infrastructure errors are not kills but still sit in the denominator.

**Bug leads**
- Stable failures on original code are leads until confirmed by hand. Only one historical bug is
  curated, so real-bug evidence is anecdotal.
