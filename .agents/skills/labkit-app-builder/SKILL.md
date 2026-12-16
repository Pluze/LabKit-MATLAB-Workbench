---
name: labkit-app-builder
description: "Use to create or substantially refactor a LabKit MATLAB App from scripts, functions, protocols, existing GUIs, workflow notes, or prose requirements. Narrow fixes that preserve the App shape remain ordinary App maintenance."
---

# LabKit App Builder

Read the root and App rules, source or protocol, closest genuinely similar App,
and affected docs/tests. Read framework rules only when its boundary may move.

Map inputs, action order, formulas, units, defaults, plots, results, exports,
failure behavior, durable state, transient state, and sensitive examples that
must become synthetic. Treat legacy code as evidence rather than architecture;
preserve science and observable contracts while discarding workspace plumbing,
hard-coded paths, globals, pauses, and exploratory branches.

Keep a narrow correction inside the current App shape unless the defect proves
a boundary change.

## Design and build

Write a short brief covering product state, capabilities, preserved behavior,
changed flow, input/commit/refresh classification, logging policy, evidence,
and manual GUI checks. Apply `apps/AGENTS.md` as the App shape authority. Add
only capabilities with a named product or lifecycle owner.

Apply the callback commit, logging, and viewport rules in `apps/AGENTS.md`.
Record only the decisions the new App needs; do not restate SDK defaults.

For a panel redesign, walk through each requested operation from the user's
starting state to its visible result. Include empty, loaded, busy and recovery
states where they exist. Check the actual input shape: a single file may
need only a compact source row, while a batch may need a list. Try the narrow
layout with wrapped status text and check the space around sliders, numeric
fields and adjacent buttons. Identify which actions need keyboard, pointer or
touch checks. An HTML prototype can settle layout choices; verify the resulting
controls in MATLAB. Report which panels and operations were exercised and
which still need hands-on inspection.

Arrange controls in workflow order. Use SDK bindings and defaults before
callback glue. For new Apps start with identity, layout and minimal state.
Add GUI-free readers and calculations, feature presentation, managed
interactions, lazy batch input and full-resolution exports only as needed.
Persist state only for an explicit continuation workflow. For refactors
follow affected contracts and existing evidence. Verify calculations, state,
renderers and exports directly before bounded GUI checks. Apply root version,
manual and Change requirements.

For Apps with input readers, validate anonymous synthetic input through the
production reader. For every App, validate its useful native-runtime outcome
using `labkit-test-planner`; a static reference App verifies displayed content
without inventing import or calculation. Keep relevant native dialog, pointer,
visual, and scientific checks explicit; clean construction is insufficient.

When the App is intended for Python delivery, use the
[Python deployment source contract](../../../docs/develop/app-authoring/python-deployment.md).
Run native Codecheck and target preflight for the owning App root and selected
package form. Exercise the delivered package with the same canonical inputs,
scientific expectations, and observable workflow as the MATLAB App.

Use `labkit-boundary-guard` before changing a public facade,
`labkit-scientific-change-guard` when scientific meaning changes, and
`labkit-test-planner` for evidence. Report preserved science, changed flow,
validation, manual checks, and intentionally App-local behavior.
