---
description: Run the LLM eval suite and summarise regressions against the last saved run
---

Run the ReviewPulse evals and report what changed.

1. Run `.venv/Scripts/python -m evals.run_tagging_eval $ARGUMENTS` (Windows) or `python -m evals.run_tagging_eval $ARGUMENTS`.
2. Run `pytest evals -q -p no:warnings` and collect any failures with their reasons.
3. Compare the new `evals/results/tagging_*.json` with the previous one, if there is one. Report metric deltas per model.
   Flag any drop of more than 5 percentage points.
4. For each failing deepeval case, give one line each: case id, metric, judge reason, and your hypothesis
   (prompt, tool description, or data).
5. Don't change prompts or code. Only propose the next change, with its expected effect.
