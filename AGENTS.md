# LabKit Agent Constitution

LabKit is a MATLAB app workbench. Apps are products; `+labkit` is a small
reusable foundation. Prefer the same results with clearer ownership and less
code.

## Scope and guidance

Read applicable ancestor `AGENTS.md` files including intermediate scopes, reusing
loaded guidance. Start with affected source, tests and docs. Read the owning
manual for changed contracts under `docs/develop/` (app-authoring, framework,
libraries, testing or release) or `docs/use/apps/`.

Use `labkit-agent-governance` for agent instructions, metadata, evaluations,
agent scripts and the active migration ledger. Give each rule one owner:
global invariants here, local contracts in scoped AGENTS, procedures in Skills,
repeatable mechanics beside the consumer. Keep CI helpers in `.github/scripts/`,
catalog support in `tests/+labkittest/` and agent helpers in the owning Skill.
Never add root `scripts/`. Automate recurring cost within scope or report it.
Validate changed governance through its Skill.

Read conditional references only as needed. Supporting Skills inherit task
mode and authorization. Reviews stay read-only. Continue authorized work,
asking only for consequential unresolved choices or permission boundaries
and identifying the blocking instruction. Honor explicit durable policy.
Require repeated current evidence before generalizing a one-off correction.

Use `.agents/migration_guide.md` only for active architecture migrations or
compatibility retirements, creating it with the first owned entry and deleting
it at closure. Keep roadmaps there, current facts in source/tests/manuals,
accepted rationale in structured Changes and delivery evidence in the PR.
Derive artifacts from accepted baseline, outcome and evidence. Omit discarded
drafts and session corrections. Keep historical comparisons only for necessary
audit, scientific, safety or compatibility context.

Use `labkit-scientific-plotting` alongside destination authoring for creating
or revising plots, collections, reports or data-driven slides from supplied
or referenced data or existing scientific figures, including quick plots.

## Architecture and implementation
- Preserve required science and supported user outcomes unless explicitly
  changed. Replace flawed designs coherently. Trace and migrate consumers,
  removing superseded code and tests. Internal shape and accidental behavior
  alone never justify wrappers, aliases or parallel state. Retain compatibility
  only for identified external consumers or saved-data promises, with an owner
  and retirement condition. Resolve scientific or compatibility uncertainty
  before removal.
- In every LabKit target, switch pages in both the left control pane and the
  right workspace with directly visible, tiled buttons. Wrap buttons onto
  additional rows when space is tight. Never replace page buttons with a
  dropdown, menu, or overflow selector. Linked pages share one button set.
- Keep one authoritative App entry and workflow across compiler targets.
  Extend shared compiler and runtime semantics for missing capabilities and
  let Preflight report unsupported source. Never specialize translation by App
  identity or hide a capability behind a target-specific branch. Adapt
  platform services at the shared runtime boundary only when the same
  operation and result are preserved, including data types and metadata.
  If translation is impossible or prohibitively expensive, withhold the whole
  App from that target. Keep the failed Preflight visible and exclude the
  App from that target's distribution until equivalence is verified.
- Apps own formulas, thresholds, units, workflows, plots, results, exports,
  failures and wording. See `apps/AGENTS.md` for product contracts and
  `+labkit/AGENTS.md` for libraries and SDK boundaries. Promote only stable
  domain-neutral contracts useful beyond one App. Prefer App-local ownership,
  then extending a focused API, then private framework support. A new public
  API requires multiple Apps needing the contract or a verified need that
  would make an existing API ambiguous. Use `labkit-boundary-guard` to decide.
- Converting App struct state to classes, merging all Apps into one entrypoint,
  or changing implementation language requires an explicit user decision.
- Call fixed production symbols directly so static analysis, dependency
  discovery, and refactoring can see them. Use `eval`, string-based `feval`,
  or `str2func` only at a genuinely dynamic extension or compatibility
  boundary with closed input validation, explicit ownership, and contract
  tests; never construct a callable symbol from untrusted project or user
  data. `assignin` is permitted only for an explicit result export to the
  literal `base` workspace and a literal MATLAB variable name, with a
  data-shaped value and contract tests; never use it to inject runtime
  objects, handles, callbacks, or dynamically named state.
- Keep callback-local glue local when that makes workflow order clearer.
- Path collections use string or cell arrays. A scalar folder becomes
  `string(folder)`; never reshape an unknown char path with `(:)`.
- Scientific constants have semantic names and nearby rationale. Structural
  indices, UI geometry, versions, and synthetic fixtures are exempt.

## Dependencies and scientific replacements
- Production Apps use only Base MATLAB, their own package and public LabKit
  facades declared by their Definition. No optional Toolbox calls or
  acceleration, direct Python/Conda, Java, .NET, shell, MEX/native, ActiveX/COM
  or vendor SDK access. No vendor types or handles in App state or callbacks.
- MATLAB code including facades, launchers and shipped tools otherwise uses
  Base MATLAB and repository code only. The only production secondary-runtime
  calls are the exact Codecheck-ledgered private NI-DMM adapters and Launcher
  packaging call. New dependencies and facades require architecture decisions.
  Hardware adapters use only approved user-installed official runtimes,
  never downloaded, installed, bundled or redistributed by LabKit. Expose
  MATLAB values and opaque repository tokens, diagnose availability without
  opening hardware, revalidate on connect and return documented outcomes
  for missing, incompatible, busy, disconnected and read failures.
- Only private Launcher packaging may call the fixed locked LabKit Python
  build CLI with a data-only Package Request and progress/exit reporting.
  Native execution stays within Base MATLAB. Test shell calls are limited to
  exact marked ledger entries for isolated MATLAB, Git or filesystem-link fixtures.
- Product ownership follows the documented MATLAB function contract, not a
  namespace prefix. Base MATLAB `backgroundPool`, explicit
  `parfeval(backgroundPool,...)`, and `parallel.pool.PollableDataQueue` are
  permitted background primitives; without Parallel Computing Toolbox they
  provide one worker. Do not use `parpool`, `parfor`, `spmd`, Toolbox pool or
  cluster objects, or implicit `parfeval` dispatch in production.
- Use `labkit-boundary-guard` before adopting background execution. Never
  default to background workers, move whole UI/state callbacks onto them or
  add generic SDK tasks to mask synchronous work. A viewer that must survive
  a hung client needs an independent MATLAB process managed by the user or
  environment. Workers, timers and same-client figures cannot isolate it.
  Production code must never shell out to start it.
- Clean CI runtimes without optional Toolboxes are the executable dependency
  boundary. Keep fixed production symbols directly visible, exercise shipped
  paths there, and add a focused source guard when retiring a concrete Toolbox
  entry point so the dependency cannot silently return.
- When replacing a Toolbox implementation affects numbers, scientific meaning,
  branching, exports, or later calculation, identical inputs must be
  idempotent and tests compare App-consumed outputs against preserved reference
  evidence within a justified tolerance. Visual similarity is not parity
  evidence; the retired Toolbox call must not remain in production or tests.

## Documentation

Human sources are Markdown under `docs/` and public MATLAB help. Read
`docs/AGENTS.md` when changing those contracts and use
`labkit-documentation-maintainer` for the affected procedure. Generated `site/`
is ignored output; never track or hand-edit it. Agent instructions are not
reader pages. Classify documentation impact before final integration, including
an evidence-backed no-current-doc-change result in the PR when appropriate.

## Sensitive data

Never track real lab files, local/shared-drive paths, original filenames,
subjects, users, device IDs, timestamps, proprietary metadata, or recognizable
sample values. Convert reproductions into minimal synthetic structure with
generic labels. Search the diff for identifying remnants before commit.

Private apps live in their own repositories under ignored
`private_apps/apps/` or `LABKIT_PRIVATE_APP_ROOTS`; keep their code, docs,
tests, history, and details out of the public repository.

## Validation

Use `labkit-test-planner` for selectors, test design/execution, fixtures, GUI
checks and CI repair. Reuse matching evidence and test real contract gaps.
Final pre-PR `changedFast` includes `codecheck` and `docsCheck`. Required CI
owns full platform evidence. Repair and rerun failed owners without repeating
broad gates unless scope intentionally widens. Development Feedback is
non-gating. Inspect it only on request, for checkpoint evidence or blockers.

Run MATLAB and every `gh` command with host runtime/network permissions from
the first attempt. Sandboxed Keychain failures do not justify reauthentication.
Diagnose launcher access before treating pre-banner failures as MATLAB errors.
Use bounded noninteractive processes, never the MATLAB Desktop/IDE or interactive
workflows in `-batch`. Never display, raise or focus windows, dialogs, figures
or browser surfaces. Set `LABKIT_GUI_TEST_MODE=hidden` and
`DefaultFigureVisible=off` before creating MATLAB test windows.

Capture a baseline before an App edit risking unintended visual changes unless
deliberately redesigning. For any GUI impact, finish hidden behavioral checks
then visually inspect final hidden renders across affected sizes and states.
Check readability, clipping, alignment and visible feedback. Use `exportapp`
with a stable MATLAB App figure. Report coverage and limits including native
dialogs, pointer feel, scientific validity and real-data suitability.

No Code Analyzer suppression pragmas. Keep scratch under ignored `artifacts/`.
Validation over 30 seconds uses its owning progress facility for named stages,
completed/total work and heartbeats at least every 30 seconds.

## Delivery and authorization
- Use a new linked worktree under `artifacts/worktrees/<task-name>/` for every
  delivery branch. Before editing, inspect local work, fetch `origin/main`,
  and branch from that exact commit. Keep the primary checkout clean on main;
  preserve unrelated worktrees and never reuse a merged branch.
- Use `labkit-checkpoint-guard` for ordinary commits and authorized pushes,
  `labkit-pr-integrator` for PR preparation, opening, updates or merge.
  Stop at the requested state. After opening, keep scope fixed except accepted
  changes, baseline reconciliation and validation repairs. Bundle related
  improvements when ownership, evidence and delivery boundaries are clear.
- Main accepts same-repository PRs only. Preserve required `CI Gate`, review,
  conversation resolution, linear history and administrator enforcement.
  Never bypass protection, push directly or force-push to main, or delete main.
- Never merge main into task branches for bookkeeping. Merge authorization
  includes necessary replay, conflict repair and task updates. Non-fast-forward
  updates require integration authorization and
  `--force-with-lease=refs/heads/<task>:<verified-old-sha>`. Inspect changed
  remote heads before preparing another candidate. Other history rewrites need
  explicit authorization.
- After merge verify the exact main-push policy run and complete the integration
  reference's cleanup. Preserve dirty or unaccepted work and fast-forward
  clean primary main to the accepted commit.
- Use the matching `.github/` template for Issues, PRs, and Release notes.
  Before writing GitHub Markdown, run
  `.github/scripts/normalize_github_markdown.py`; use `--check` for templates.
  Keep one physical line per prose paragraph and list item. GitHub owns hosted
  status; PR bodies own scope, rationale, local/manual evidence, and risks.
- Commit and explicit squash subjects use one lowercase Conventional Commit
  type: `feat`, `fix`, `perf`, `refactor`, `test`, `docs`, `ci`, or `chore`.

## Versions and releases

Version semantics belong in component metadata, requirements, saved-data
migration branches, compatibility documentation, and release records, not in
implementation names. Before a source-changing PR is merge-ready, each affected
versioned App, facade, or launcher advances exactly one direct semantic version
step from the base, updates its current manual, and records the accepted
logical change and transitions once. One cross-component decision has one
Change record. `labkit-pr-integrator` owns consolidation.

Release publication is a separate requested operation owned by
`labkit-documentation-maintainer` and its release reference. Only the exact
accepted main commit with successful policy and developer-led interactive
validation may be released. Ordinary CI does not tag or publish releases.

## Handoff

Report the requested outcome, changed files, exact validation and remaining
limits. Include branch, commit/push, PR/CI/merge, and cleanup state only when
those delivery operations apply.
