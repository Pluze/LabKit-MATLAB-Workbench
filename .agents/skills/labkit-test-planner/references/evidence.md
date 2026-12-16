# Evidence design

Read when creating or materially changing tests, fixtures, or App workflow coverage.

Apply the workflow and assertion criteria in `tests/AGENTS.md`. Distinguish
calculation/parser/migration, presenter/renderer/callback/state, generic
hidden-GUI structure and real App journeys. Select additional journeys by
distinct goals, scientific meaning, state transitions, failure recovery or
platform sensitivity. Inspect the executable assertions for each outcome.

For test maintenance, apply the oracle, retirement, and assertion boundaries in
`tests/AGENTS.md` and the Evidence Design section of `docs/develop/testing.md`.
Compare the behavior protected before and after the edit. A removed assertion
needs no replacement when its behavior is retired; otherwise identify the
surviving proof or strengthen the owning test. Use a deliberate temporary
mutation when proportionate to verify that the surviving assertion detects the
intended defect. Keep that experiment in ignored artifacts, not production.

During output-failure diagnosis, retain the transcript, identify the owned
record, and rerun the smallest evidence after correcting the assertion boundary.

For fixtures, apply `tests/AGENTS.md`: reuse ordinary values and owner-local
builders; share only across real specification consumers. Do not add fixture
protocols or retire a supported outcome merely because a fixture looks awkward.
