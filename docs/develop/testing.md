# Testing

```labkit-page
id: develop-testing
type: task
audience: maintainer
summary: Select focused evidence, run stable local and CI gates, and diagnose failures from the production contract that changed.
```

[Development index](README.md) | [Architecture](app-authoring/architecture.md) | [Developer Tools](tools/README.md) | [Documentation](documentation.md)

LabKit tests specify observable contracts. They are not organized by an implementation-stage label, suite selector, tag query, or hand-maintained test catalog. Start from the production file whose behavior changed; the test catalog determines its required evidence and executes exact test identities. A test is necessary only when its stated failure would identify a supported behavior, regression, compatibility promise, or risk decision. Executing code is not evidence by itself: an assertion must fail when the protected behavior is plausibly broken.

## Everyday Workflow

For a changed production source, ask the catalog where evidence belongs:

```matlab
addpath("tests")
labkittest.explain("apps/electrochem/cic/+cic/+analysisRun/computeCIC.m")
```

`explain` prints the exact specification folders, contracts, environments, selected identities, and the reason for every selection. Add a new behavioral spec without inventing a path, metadata, class shell, or runner command:

```matlab
labkittest.createSpec( ...
    "apps/electrochem/cic/+cic/+analysisRun/computeCIC.m", ...
    Contract="scientific", Name="PulseWindow", ...
    Reason="Regression: pulse-window bounds must remain stable.")
```

`Contract` is needed only when one source has more than one author-owned boundary. `Reason` starts with `Regression`, `Invariant`, or `Compatibility`; it records the durable behavior being protected, rather than a temporary implementation detail. The generated file contains the required `Contract:<name>` and `Env:<name>` tags plus an intentional failing placeholder. Replace that placeholder with a small behavioral proof. Remove or revise a specification when that stated behavior is intentionally retired. Never create a test by guessing a folder, a suite range, a test tag, or a wrapper class.

During an edit, execute the narrow owner and contract that changed:

```matlab
labkittest.run(Owner="apps/electrochem/cic/analysisRun", ...
    Contract="scientific")
```

Use `labkittest.run(File=...)` only when the source maps to one complete, known evidence closure. It refuses missing evidence instead of silently running a partial test. A changed analysis source normally requires its scientific behavior, result schema, and presentation consumer together.

CI workflow contract tests live beside their consumers in `.github/scripts/test_workflow_contracts.py`. They parse workflow YAML and execute the actual CI Gate shell condition against controlled job outcomes. MATLAB tests cover MATLAB behavior; workflow prose, step labels, and exact inventory counts are not test contracts.

## Test Model

Runnable specifications are under `tests/specs/`. Their owner path mirrors a production capability, and every test declares exactly one contract and one execution environment.

```text
tests/specs/
├── labkit/<package>/...
├── tools/<area>/...
├── tests/labkittest/
├── apps/<family>/<app>/<capability>/
├── apps/conformance/
├── labkit_launcher/
└── repository/
```

The owner path normally mirrors the production capability. Shared capability glue maps explicitly to the existing behavior owners that exercise it; a source folder does not require a duplicate specification folder. Session construction selects the App-owned contracts that consume its initial state. Missing declared consumers still fail planning. Do not replace source paths with logical aliases such as `framework/<area>` or `system/<area>`; contract and environment tags describe behavior without changing physical ownership.

`tests/+testfixtures/` contains only input construction reused by multiple specification owners, grouped by the App or data facade that owns the shape. Keep a single-owner fixture beside its specification; keep test-run machinery under `tests/+labkittest/`; do not create a generic `shared`, `support`, or `helpers` directory. Fixtures accept ordinary folders or values and return the production value under test rather than a test-only context, pack, artifact, scenario, or manifest model.

Contracts describe evidence, not test cost:

| Contract | Proves |
| --- | --- |
| `scientific` | calculations, numerical policies, and scientifically meaningful branches |
| `source` | source decoding, callbacks, and capability-local state transitions |
| `state` | durable/transient state transitions and reconstruction |
| `persistence` | an App-owned save/open archive or final-state restore contract |
| `result` | exports, schemas, manifests, and task identity |
| `presentation` | reader-facing snapshot data and declared layout semantics |
| `workflow` | an App-owned source-to-result user journey through the native runtime |
| `definition` / `product` | parameterized public App conformance |
| `system` | build, repository, CI, documentation, packaging, and release guardrails |

Environments are `headless`, `hidden-gui`, and `path-isolated`. Headless tests do not prove GUI behavior. Hidden-GUI product conformance proves that an App can build its declared layout; a hidden-GUI `workflow` additionally drives the native runtime through an App-owned user goal and verifies state, presentation, result, and failure semantics at the points the journey crosses. Neither proves operating-system dialogs, pointer feel, visual quality, real lab data, or scientific review. The path-isolated conformance probes every public App from a reset path boundary in the already running catalog executor. It retains the deployable path boundary and batches all App results without requiring a second concurrent MATLAB license.

Runtime specifications use `labkittest.createHeadlessRuntime` or `labkittest.createMatlabRuntime` with an explicit journal created under caller-owned temporary storage. Both seams reject omitted or empty journals before constructing a runtime; production launch owns its normal installation journal.

## Evidence Design

Each App owns one or more core journeys beginning at the same source boundary a user enters and ending at a useful result, saved continuation, or explicit failure. The journey uses the production decoder and native runtime; it must not inject a post-import state that bypasses the defect-prone boundary it claims to protect. Synthetic files are valid only when they obey the production format and are consumed by the production reader. A fixture and its consumer cannot define each other's expected answer: scientific or schema assertions come from an independent formula, preserved reference evidence, a hand-audited small case, an invariant, or a separately owned compatibility contract.

GUI evidence has three distinct responsibilities. Framework conformance proves generic controls and signals are created and dispatched correctly. App interaction evidence exercises custom signal behavior in reachable workflows and asserts its results; source-text invocation inventories cannot establish execution or behavior. Core journeys prove meaningful action order, enablement, recovery, and user-visible outcomes. Merely locating a control, matching a callback name, invoking every callback from default state, or asserting that no exception occurred is not sufficient App evidence. Disabled or state-dependent actions are exercised only in a reachable state; equivalent combinations use risk-based partitions or pairwise cases, while every scientifically distinct branch remains explicit. A terminal action such as stop, finalize, or disconnect is exercised with representative populated data when it releases a resource and then presents retained results; the test asserts the state transition committed, the resource reached its supported terminal state, and the populated presentation completed. Empty default state and producer-only assertions do not cover that boundary.

Every new or materially changed test states its oracle and should survive a counterfactual review: identify a small plausible production mutation, such as a reversed condition, stale view revision, changed unit conversion, omitted result field, or disconnected callback, that makes the test fail for the intended reason. Use mutation tooling where it is reliable, but do not optimize a mutation score or keep low-value tests solely to raise it. Negative, cancellation, invalid-input, retry, and restore paths are included when they are supported user behavior, not generated as a mechanical Cartesian product.

Maintain a test while it protects a supported outcome or detects a distinct costly regression. When reviewing deletion, name the behavior it protects, its independent oracle, and the surviving evidence for that behavior. Retire tests of removed behavior with their fixtures and documentation. Replace assertions tied to internal method inventories, constant bookkeeping fields, or incidental counts with observable outcomes; do not add a new absence check for each removed detail. Small synthetic catalogs can prove discovery and parameterization without duplicating the current application's entire test inventory. Keep boundary checks for supported compatibility, safety, and dependencies.

These maintenance choices follow [Google's unit testing guidance](https://abseil.io/resources/swe-book/html/ch12.html): tests should tolerate internal refactoring, expose behavior through the owning interface, and remain clear about their expected result. [The Practical Test Pyramid](https://martinfowler.com/articles/practical-test-pyramid.html) recommends focused behavioral evidence and avoiding duplicated coverage across layers. Neither a fixed test ratio nor test-count reduction is a LabKit success criterion.

This model follows mature project guidance to test user-visible behavior and resilient interaction boundaries ([Playwright](https://playwright.dev/docs/best-practices), [Testing Library](https://testing-library.com/docs/guiding-principles)), separate unit, integration, and functional GUI evidence ([napari](https://napari.org/stable/developers/contributing/testing.html), [Qt Test](https://doc.qt.io/qt-6/qtest-overview.html)), and reserve deterministic image comparison for an actual visual contract ([Matplotlib](https://matplotlib.org/stable/devel/testing.html#image-comparison-tests)). LabKit adapts those ideas to deterministic scientific oracles and Base MATLAB runtime constraints rather than copying another project's suite structure.

## Assertion Boundaries

Assert the smallest producer-owned value: a returned field, record, event, identifier, artifact, or observable state transition. Diagnostic presentation is not a substitute for that contract. If a console record matters, identify it by a stable semantic marker, assert its multiplicity and fields, and attach the complete captured output as the assertion diagnostic. Do not count every newline or nonblank line in an `evalc` transcript; ambient warnings and runner diagnostics are not part of the record unless its supported interface says otherwise. Require an exact complete transcript only when that text is itself a supported user or developer interface.

When an unexpected console line causes a failure, retain its content before assigning a cause. A platform or MATLAB-version correlation is evidence about where the symptom appeared, not proof that the runtime produced it.

## Build Tasks

Use stable Build tasks for branch and CI gates:

```bash
buildtool
buildtool headless
buildtool apps
buildtool codecheck
buildtool docs
buildtool docsCheck
```

| Task | Purpose |
| --- | --- |
| `changedFast` | Default final local pre-PR review gate, also selected by bare `buildtool`. Runs `codecheck` and `docsCheck`, then selects the task delta from the merge base with fetched `origin/main`, including committed changes, staged and unstaged edits, deletions, and untracked files. Without a task delta it selects local edits or, on a clean checkpoint, `HEAD^..HEAD`. |
| `headless` | Every headless catalog identity. |
| `apps` | Every hidden-GUI identity followed by the reset-path isolation probe for every public App in the same MATLAB build. |
| `codecheck` | Lightweight pre-commit gate over all public-repository MATLAB source. Prints one `CODECHECK_RESULT` line and fails unless analyzer issues, suppressions, compatibility recommendations, and unreviewed secondary-runtime calls are all zero. Accepted private workspaces retain their own runtime policy. |
| `docs` / `docsCheck` | Render the ignored local site or verify deterministic source-derived output. |

The default `buildtool` command runs `changedFast`; name a specialist task only for broad headless or App-boundary investigation, code analysis, or documentation generation. `changedFast` first requires clean code analysis and deterministic documentation, then prints whether its test plan is `focused-local` or `full-profile`, semantic reasons, exact identities, and any explicitly ignored paths. For App source it runs the owning contracts and their catalog consumers. A scientific facade also selects definition conformance and hidden workflows for public Apps that declare the facade in their requirements. Framework, Build, catalog, and repository-policy paths select explicit bounded system evidence. The test planner delegates documentation paths to `docsCheck` and agent guidance and metadata to the Python governance validator. Executable changes still select their own evidence. Local `site/` output is ignored by Git. An unknown path is a planning error: declare its production role or an explicit no-test classification rather than widening the run.

Fetch `origin/main` before the final task gate so its baseline is current. Renames contribute both their old and new paths; deleted paths still require classification and surviving owner evidence. If an entire owner is retired, a missing-contract result requires an explicit retirement and consumer review rather than silently treating deletion as passing evidence.

Use `labkittest.explainChanged` to inspect that decision without executing tests. It prints each changed path's classification, selected evidence, and any manual boundary. The local result describes the selected test identities. Required CI adds the relevant MATLAB platforms, Python packaging, and documentation evidence.

Run focused behavior during iteration. Run `changedFast` once when the task branch is ready for final PR review. CI owns broad platform validation; do not repeatedly run broad tasks after each small edit.

Every push to a non-`main` task branch starts non-gating `Development Feedback`. Python toolchain pushes run all-public Python source preflight on Ubuntu. MATLAB or documentation changes use latest Base MATLAB and pass the complete GitHub push range to the changed-path planner. A push can require both checks. This job is rapid cross-environment author feedback only: a green result does not establish merge safety, replace the one local pre-PR `changedFast` checkpoint, or replace the required PR checks. A new push cancels older MATLAB feedback on that branch. Manually dispatched Python packaging and release rehearsals run independently of MATLAB feedback, and each new run supersedes an older run of the same type and release profile. The workflow checks for an open PR both before checkout and again before MATLAB setup, so a PR created while lightweight feedback is starting can take ownership before expensive duplicate work begins. A manual dispatch with the default inputs runs the complete MATLAB feedback lane. Read the non-gating result when its evidence is needed rather than monitoring it throughout ordinary development.

## CI and Manual Evidence

For changes requiring the full platform matrix, Continuous Integration separates MATLAB-version compatibility from desktop platform compatibility instead of repeating their Cartesian product. Clean Linux and Windows R2022b runtimes run `headless` and `apps` at the minimum supported MATLAB boundary. Current Linux runs both profiles in one clean runtime so setup cost and installation tail latency are paid once. Current Windows and Apple Silicon macOS run the platform-sensitive `apps` profile; the full headless catalog is not repeated on those current-version jobs. The `apps` runner groups hidden-GUI identities and the path-isolated conformance by environment, continues to the isolation group after ordinary GUI test failures, and writes one combined JUnit result. No job installs optional Toolboxes. Linux App jobs use a real virtual display service. Apple Silicon macOS splits the complete App catalog into three deterministic, disjoint identity partitions to bound the native-rendering tail. All three partitions are required by `CI Gate`; together they run every original identity exactly once, including the complete reset-path probe in one partition. Local `buildtool apps` remains complete by default. To reproduce one CI partition, set both `LABKIT_TEST_SHARD_INDEX` and `LABKIT_TEST_SHARD_COUNT` before the App task; the planner rejects invalid or empty partitions and records their scope as `profile-shard`. The current Linux runtime is cached between runs; floor and desktop-platform installations remain clean and uncached. CI also runs `docsCheck` once and uploads catalog artifacts after failures.

For macOS CI reproduction, also set `LABKIT_TEST_SHARD_TIMINGS=.github/app-test-costs.json`. The planner assigns longer estimated tests first to the currently lighter partition, breaking equal-cost ties by identity and equal-load ties by partition index. Missing identities use the median cost; removed identities are ignored. Costs never filter the catalog, and invalid timing records fail planning. The checked-in hints come from successful native App JUnit observations; refresh them when workflow costs change by downloading both complete macOS partition reports and running:

```bash
python3 .github/scripts/app_test_costs.py \
  --junit /path/to/apps-1/junit.xml /path/to/apps-2/junit.xml \
  --output .github/app-test-costs.json
```

Multiple observations per identity use their median. Historical timings guide scheduling; they do not set a test timeout, skip an identity, establish passing evidence, or guarantee future wall time. Without timing hints, explicit local partitions retain deterministic ID-based distribution.

`CI Gate` is the required aggregate result. `main` accepts pull requests only from same-repository short-lived task branches; branch names carry no product, agent, or workflow semantics. Policy checks verify source ownership, direct semantic version steps, and matching structured Change records. Strict branch protection rejects direct pushes and requires the pull request to be current with `main`. The accepted `main` push records policy for the exact squash commit. It reuses the preceding PR's Python routing and validation only when GitHub associates that commit with the accepted same-repository PR and a successful CI run recorded the identical merge tree and base. The evidence expires after 14 days. Missing, expired, or mismatched evidence triggers a fresh four-platform Python run. If those protection assumptions change, restore full validation on `main` pushes.

Job summaries identify the profiles actually run, failed test identities, available diagnostics, artifacts, and manual boundaries. A cancelled or skipped required profile is incomplete rather than passing. Read the summary first, then inspect only the named failing artifact or log.

Every PR runs repository policy and compares the tested merge result with its first parent. MATLAB, Python and documentation needs are accumulated independently across the complete diff.

| Changed boundary | Required validation |
| --- | --- |
| Agent guidance and metadata | Repository policy, including the governance validator |
| Manuals, README, documentation rendering | `docsCheck`; renderer source also selects its catalog owner |
| Launcher layout and other bounded MATLAB source or tests | Catalog evidence on Linux R2022b; bootstrap and platform-sensitive boundaries also run on current Windows and macOS |
| App source and App-owned tests | Changed-path catalog on Linux R2022b; native workflows and isolated launch evidence also run on current Windows and macOS |
| Scientific facade | Direct facade tests, dependent App definition checks and workflows; hardware facades also run on current Windows and macOS |
| Shared SDK, contract facade, catalog infrastructure, shared fixtures or build | Full MATLAB profiles |
| Python compiler and source coverage | Linux source preflight, compiler checks and source package workflows |
| Python runtime, distribution targets and lockfiles | Four-platform Python packaging and runtime validation |
| Unknown paths, unbounded removals or changes to the required CI routing | Full validation |

For MATLAB and App source that may affect Python packaging, the packager resolves the public App declaration and linked source closure. A changed declared facade also affects Apps using its Python adapter. Linked-source changes run source preflight and the available packaged workflows for the selected Apps on Linux. When the affected Python package declares serial or NI-DMM dependencies, CI retains the four-platform matrix for the device driver boundaries. The combined workflow package remains one unit of evidence. Python dependency discovery failures require the full Python matrix. The MATLAB focused job reports when ownership cannot be resolved and escalates coverage. A declared owner whose required test evidence is missing fails validation. The CI summary shows the selected routes and the catalog artifacts list exact tests. Desktop App jobs run the selected native and isolation evidence. Platform-sensitive bootstrap, hardware and deployment changes also retain their selected headless contracts on desktop. Every accepted `main` push starts Documentation Pages, which generates ignored `site/` output from that exact source.

Manual App validation remains required for native file dialogs, visual design, pointer interaction, real-data suitability, and scientific interpretation. Use synthetic, minimal fixtures in automated tests. Never add real lab files, local paths, subject/device identifiers, timestamps, or proprietary metadata.

## Artifacts and Failures

`labkittest.run` writes one folder beneath `artifacts/runs/<RunName>/` by default. Build tasks set `ArtifactsRoot` to `artifacts/test-results`, with the profile as the run name. An explicit `ArtifactsRoot` overrides the location:

```text
manifest.json       run identity
plan.json           exact selected identities and reasons
events.jsonl        progress and heartbeat stream
active-test.json    latest machine-readable progress state
junit.xml           CI result exchange
summary.json        pass/fail summary
```

The progress counter covers the whole run, including transitions between headless and hidden-GUI tests. To reproduce a failure, copy the full `Class/method` name from the CI summary, including any parameter suffix, and pass it to the runner:

```matlab
labkittest.run(Id="AppSmokeConformanceSpec/materializesDefinitionAndLaunchesDefaultState(App=ecg_print)")
```

The runner selects one case-sensitive identity, uses its declared environment, and writes the normal evidence artifacts. Use an owner or source selector when the failure boundary is still unknown. An unknown identity or missing contract fails planning.

### CI Repair Loop

Once the pull request exists, required CI owns the broad platform claim. For a failed check:

1. let an already-running platform matrix finish when its remaining jobs can still provide independent failure evidence; collect the complete set of failed identities before pushing another head;
2. inspect only the failed checks and logs for those exact failing identities;
3. reproduce each method, specification file, or smallest owner/contract locally when reproduction is useful;
4. repair the smallest responsible source boundaries and rerun only that focused evidence;
5. batch the verified repairs into one push to the existing PR branch and let CI rerun its required profiles.

An early repair push is appropriate only when a prerequisite failure, such as branch policy, checkout, dependency setup, or test discovery, prevents the remaining jobs from producing useful evidence. A first completed test failure is not evidence that the matrix has no other failures. Do not invalidate a mostly complete run merely because the first failure is simple to repair.

Do not run `changedFast`, `headless`, `apps`, or the complete local matrix after every CI repair. The one pre-PR `changedFast` run remains the local integration checkpoint; CI re-establishes the complete claim after later focused fixes. Re-run a wider local closure only when the repair itself expands the intended behavior, component ownership, or compatibility boundary beyond the original failure.

When a mapped layout change leaves a non-automatable boundary, its plan can name a manual check. It is printed and recorded in `plan.json`, but it never makes an automated run pass. Manual checks are limited to native dialogs, pointer behavior, visual design, real-data suitability, and scientific interpretation; they cannot replace an automated calculation, state, export, migration, structural-GUI, or workflow proof.

For deterministic rendering regressions, use `labkittest.visualEvidencePath(name, extension)` and write the production image there. Keep an automated assertion over that same file; the retained image supports human or visual-model review but is not itself a passing test. CI includes each profile's `visual-evidence/` folder in the platform artifact.

## Native graphics capabilities

Clipboard and complete-interface capture depend on MATLAB's native display capabilities as well as its ability to construct hidden controls. `labkittest.nativeGraphicsCapability` independently probes the relevant Base MATLAB operation once per capability in each MATLAB process. Only a successful probe or a recognized batch-display limitation is reused; unexpected errors still fail immediately. Each owning specification continues to exercise and assert its actual product output. When it succeeds, owning tests assert actual pixels, copied-document outcomes, and cleanup. When batch startup rejects the probe with a recognized native display error, the same tests assert the product's matching failure, unchanged data, no false success record, and temporary-figure cleanup. This is explicit failure-path evidence rather than a skipped test; unrelated errors still fail. Batch results do not establish interactive clipboard support for an engine whose native probe was unavailable.
