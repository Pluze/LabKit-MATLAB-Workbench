# Require an explicit decision for unversioned changes

```labkit-change
id: CHG-20261220-change-declarations
date: 2026-12-20
type: fix
compatibility: compatible
component: repository
```

## Why

A PR can introduce a build capability, change CI evidence or alter a maintenance procedure without advancing a product version. A component history check cannot tell whether the author reviewed these changes.

## What changed

The PR template and repository policy require a [coverage declaration](../../develop/documentation.md#declare-coverage-in-a-pull-request) for each affected area. Authors cite a Change added or updated in the PR or explain why the work needs no new record. The local PR inventory checks the same Markdown as CI.

## Impact

A missing declaration blocks integration even when the PR already has an App transition. Editing the description triggers validation again. One cross-cutting decision can cover multiple areas.

## Compatibility and limits

Existing records and product versions are unchanged. The check verifies the declaration and cited identity. Reviewers still judge whether the rationale covers each decision and whether an exclusion is appropriate.
