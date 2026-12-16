# Evaluating agent guidance

Use the current official [Skills guide](https://learn.chatgpt.com/docs/build-skills),
[AGENTS discovery guide](https://learn.chatgpt.com/docs/agent-configuration/agents-md),
and, for model-specific changes, the requested model's
[official guidance](https://developers.openai.com/api/docs/guides/latest-model).
Fetch the current pages; do not infer a model-specific recommendation from age
or file length alone. Separate official requirements from repository conventions.

Keep positive and negative activation cases that distinguish neighboring jobs.
A mistaken proposed method can still belong to the Skill that corrects it;
activation means ownership, not endorsement. Cross-Skill cases describe genuine
collisions without requiring every possible combination. Include natural user
wording rather than encoding the intended procedure in every prompt.

For material behavior changes, evaluate task outcomes as well as selection:
review stays read-only, existing tests are reused, authorized replacements do
not accumulate wrappers, and PR delivery stops at the requested state. Use an
independent forward pass when available and authorized; provide the task,
instructions, and raw fixtures without the expected answer. Keep side effects
in a temporary workspace and simulate external actions unless authorized.
Record model, cases, observed results, and limits separately from static checks.

Keep durable expectations in `behavior-evals.json`; they are review scenarios,
not assertions that a model has passed. Prefer a few discriminating cases over
wording/heading checks. Report selection accuracy separately from completion,
unnecessary actions, unintended writes, and unnecessary clarification. Only
claim measured improvements supported by comparable before/after evidence.

## Compare revisions

Freeze the cases before editing instructions. From the baseline tree, print
blind inputs for independent sessions with the same model, effort, tool access
and initial task state. Keep the answer key with the reviewer.

```bash
python3 -c 'import json; cases = json.load(open(".agents/skills/behavior-evals.json", encoding="utf-8"))["cases"]; print("\n".join(c.get("trial_language", "en") + " " + c["prompt"] for c in cases))'
```

For a specified trial language, prepare the translation once from the English
prompt without the answer key. Keep it in ignored artifacts and pass identical
wording to both sessions. Do not send language tags or scoring criteria.

Replay each selected prompt on both revisions. Record the case ID, revision,
model, selected Skills, observed actions and result in the PR evidence. Score
selection independently of whether all expected outcomes occurred and no
forbidden action occurred. Mark missing observations untested. Separate
simulated decisions from executed workflows. A new unauthorized operation,
privacy breach or unsupported scientific change blocks acceptance regardless
of aggregate scores. Report time, tool calls or tokens only when measured
comparably. Keep raw trial material in ignored artifacts.
