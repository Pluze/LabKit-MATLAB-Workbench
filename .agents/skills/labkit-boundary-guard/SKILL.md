---
name: labkit-boundary-guard
description: "Decide LabKit public API, package ownership, helper promotion, runtime dependency, and background-execution boundaries. Ordinary implementation within an unchanged private or App-local boundary does not require this workflow."
---

# LabKit Boundary Guard

Read applicable ancestor rules and affected code/tests. Read architecture and
the owning manual when their boundary is being decided. Treat `+labkit/AGENTS.md` as the authority for current
framework and facade contracts.

## Decide ownership

Apply the root decision order. Promotion needs a domain-neutral contract,
independent tests and two real consumers or a clear fit in an existing facade.
Duplication or callback size alone proves neither reuse nor a public API need.
Keep framework lifecycle mechanics private unless App authors need a stable
contract meeting both root and SDK public criteria.

For App facade calls verify Definition ranges, conformance coverage and
runtime enforcement before native window creation.

## Guard the Base MATLAB boundary

Trace each changed production dependency to its direct callable and owner.
Apply the root exceptions and `+labkit/AGENTS.md`. Verify private hardware
adapters against the Codecheck ledger's exact files and counts, non-opening
diagnostics, stable failure outcomes and MATLAB-native values.
Do not retain an optional Toolbox call behind `exist`,
`license`, `try/catch`, acceleration, or fallback logic; replace it or report an
architecture blocker.

Use `matlab.codetools.requiredFilesAndProducts` as advisory discovery, not as
sole proof: trace every non-MATLAB product to a direct source symbol because
name collisions can produce false positives. Search the complete production
diff for that symbol and qualified package, run focused behavior without the
product, and rely on clean no-Toolbox CI for executable closure. When retiring
a concrete Toolbox gateway, add the smallest source guard that prevents its
return. Do not create a product-debt registry.

For background proposals read [background execution](references/background.md).

## Prove the result

For public additions, require complete help, focused tests, facade version,
owning docs, and component history. For an App SDK extension, also show repeated
App need or a framework-owned lifecycle/consistency problem and explain how the
paved road becomes simpler.

Run owner evidence, project boundary guardrails, and downstream App or GUI
evidence when the App-facing contract changes. Use `labkit-test-planner` to
select it. Report the accepted ownership, material rationale not recoverable
from the final diff, intentionally local/private behavior, validation, and
manual checks.
