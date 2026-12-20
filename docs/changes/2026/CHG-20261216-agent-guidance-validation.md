# Validate instruction routes and behavior scenarios together

```labkit-change
id: CHG-20261216-agent-guidance-validation
date: 2026-12-16
type: chore
compatibility: compatible
component: repository
```

## Why

A procedure can refer to a missing Skill or manual even when its own metadata parses. Isolated checks also miss conflicting expectations across procedures.

## What changed

Repository validation follows referenced Skills and documentation routes in scope, checks instruction-chain size and validates the shared behavior scenarios against the available Skills.

## Impact

Maintainers can find broken guidance and malformed expectations when they change a procedure.

## Compatibility and limits

Structural checks establish that the instructions and scenarios can be located and interpreted. They cannot demonstrate how a model will perform the task.
