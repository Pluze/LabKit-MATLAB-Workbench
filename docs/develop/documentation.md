# Documentation Architecture

```labkit-page
id: develop-documentation
type: reference
audience: maintainer
summary: Maintain LabKit's reader model, authored source contracts, static renderer, generated navigation, and documentation validation boundary.
```

This manual defines the LabKit reader model, source contracts, static renderer, and validation boundary. Start at the [documentation home](../README.md) to use LabKit rather than maintain its documentation.

## Reader Model

Every page has one primary reader and one primary reading intent.

| Audience | Expected outcome |
| --- | --- |
| New user | Understand LabKit, install it, open an App, and obtain a first result. |
| App user | Complete, verify, recover, and report one supported laboratory task. |
| Scientific user | Interpret units, formulas, defaults, provenance, assumptions, validation, and limitations. |
| App developer | Build or extend an App against supported framework and library contracts. |
| Maintainer | Change, test, document, release, and diagnose the repository safely. |

The supported page types are:

| Page type | Reader question | Required shape |
| --- | --- | --- |
| `landing` | Where should I go? | Scope, choices, selection criteria, shortest next action. |
| `tutorial` | How do I obtain a first complete result? | Prerequisites, supplied inputs, ordered path, expected observations, next step. |
| `task` | How do I achieve this goal? | Goal, prerequisites, steps, verification, recovery, related concept/reference. |
| `concept` | Why does this work this way? | Context, model, assumptions, tradeoffs, consequences, related tasks. |
| `reference` | What exactly is supported? | Syntax or fields, values, defaults, units, errors, compatibility. |
| `troubleshooting` | What does this symptom mean? | Symptom, evidence, likely cause, corrective action, escalation boundary. |

A page can contain several section types when one reader needs them together. Split only when a child page has an independent reader goal, enough substance to stand alone, and a stable destination; page types are writing constraints, not a requirement to create one file per type.

## Information Architecture

The top level uses one classification axis: the reader's current intent. Audience labels and page types shape content inside a path; they do not create competing global sections.

The header exposes **Use**, **Develop**, and **Reference** for current work, plus **Changes** for historical rationale. Use includes installation, version selection, the Launcher, the App catalog, and every App manual. Develop covers the complete source lifecycle: App authoring, architecture, framework and libraries, data design, private Apps, testing, documentation, tools, and release. Reference is the lookup mode for exact callable and schema contracts. Changes answers why accepted behavior changed and always returns the reader to current guidance.

Every rendered page uses the same discovery layers:

1. Global navigation moves between the four reading intents without exposing repository folder ownership as a reader choice.
2. Breadcrumbs show the current route from Home through its section and owning page.
3. The left navigation shows only the current section, family, or package context; it never reproduces the full site or the complete Change archive.
4. The page outline links only the current page's major headings and moves into a compact disclosure on narrower screens.
5. The footer links the generated documentation map, Changes, GitHub, and Support.

The GitHub README and documentation home introduce the Workbench through representative scientific workflows and give readers direct download and App catalog links. They also route readers to detailed setup, API lookup, authoring, and accepted changes. Section landings help readers choose a path. The generated **All documentation** map exposes the whole current structure without a second authored list.

## Fact Lifecycle

LabKit uses four independent fact owners:

1. Current manuals and MATLAB help describe behavior that is supported now.
2. Change records explain one accepted logical change without requiring a reader to reconstruct commits or pull requests.
3. GitHub Releases aggregate reader-visible changes in one published version and own the exact tag.
4. Pull requests, tests, CI, and workflows preserve delivery evidence.

Do not turn change records into commit logs or validation reports, release notes into repeated change narratives, or current manuals into a history of former implementations. The live documentation tree preserves accepted current behavior and the reasons behind meaningful changes without carrying old routes or obsolete schemas.

## Source Tree

```text
docs/
  README.md
  use/
    README.md
    upgrade.md
    apps/
      README.md
      <family>/README.md
      <family>/<app>/README.md
  develop/
    README.md
    app-authoring/
    framework/
    libraries/
    data-design/
    private-apps.md
    testing.md
    documentation.md
    release.md
    tools/
  reference/
    README.md
    schemas/
  changes/
    README.md
    <year>/
```

Executable renderer code and synthetic fixtures live under `tools/docs/`. Generated HTML and assets live only in the ignored `site/` tree or a deployment artifact. No executable MATLAB file belongs under `docs/`. The renderer additionally creates `map/`, `changes/components/`, and `changes/years/` index routes; these views have no handwritten Markdown mirrors.

Store public illustrations as WebP files under `tools/docs/assets/` and link to them with relative Markdown paths and descriptive alternative text. Use synthetic inputs for App screenshots. The renderer copies the asset into the site and validates that the generated image path resolves. Reuse a screenshot across README and the site when it illustrates the same task.

### Refresh App previews

Refresh screenshots after a visible workflow change or during release preparation. Use a clean public checkout with no private App roots. The site and README read committed WebP files. Ordinary builds use those assets directly.

Use a fresh MATLAB batch session with hidden figures. Set the preview folder only for the current session. Start with the affected workbench owner, for example EIS.

```matlab
setenv("LABKIT_GUI_TEST_MODE", "hidden")
set(groot, "DefaultFigureVisible", "off")
addpath("tests")
labkittest.setup()
folder = fullfile(pwd, "artifacts", "previews");
if ~isfolder(folder), mkdir(folder); end
setenv("LABKIT_PREVIEW_DIR", folder)
labkittest.run(Owner="apps/electrochem/eis/workbench", Contract="workflow")
```

For a full refresh, replace the last call with the following commands. The workflow checkpoints export hidden App figures after applying synthetic data. The Launcher uses its public catalog. NI-DMM Recorder uses a synthetic buffer through the recording presenter. Mark-10 Monitor already exports its analysis page as part of the workflow.

```matlab
labkittest.captureLauncherPreview()
labkittest.captureInstrumentPreview()
specs = dir(fullfile("tests", "specs", "apps", "*", "*", "workbench", "*WorkflowSpec.m"));
for spec = specs.'
    owner = extractAfter(string(spec.folder), fullfile(pwd, "tests", "specs") + filesep);
    result = labkittest.run(Owner=replace(owner, filesep, "/"), Contract="workflow");
    if contains(owner, "mark10_monitor")
        copyfile(fullfile(result.Artifacts.Folder, "visual-evidence", "mark10-multi-window.png"), fullfile(folder, "mark10-monitor.png"))
    end
end
```

Inspect each PNG for an informative result, readable controls, synthetic labels, and absence of local paths, clock readings, or device identifiers. Repeat the capture at a better point in the workflow if necessary. Use a local WebP encoder such as `cwebp` for the approved images. For example, run `cwebp -q 90 -resize 1440 0 artifacts/previews/eis.png -o tools/docs/assets/eis-workbench.webp` from the checkout root. Keep each file named after the App manual folder with the suffix `-workbench.webp`. The README links a selection of these files, each manual links its own image, and the catalog renderer reuses the same asset by App ID.

The App catalog table owns task, guide, input, output, and runtime text. During release preparation check its Python availability labels against the release archive's manifest and separately packaged Apps. Run `buildtool docsCheck` and inspect the rendered catalog and manuals on wide and narrow screens.

Moving a source changes its public route. Update current internal links and launcher destinations in the same change. LabKit does not generate redirects, legacy aliases, archived routes, or parallel retired navigation.

## Page Metadata

Every current narrative page contains exactly one `labkit-page` block immediately after its level-one title:

````text
[Level-one title: Connect a Mark-10 monitor]

```labkit-page
id: mark10-connect-monitor
type: task
audience: app-user
summary: Connect a supported gauge and verify live acquisition.
```
````

The parser accepts only the documented keys and values. `id`, `type`, `audience`, and `summary` are required. Current authority is implied. The route comes from the source path and is not a compatibility identity. App and package discovery derive current-page component ownership; authors do not repeat it here.

Legal audiences are `new-user`, `app-user`, `scientific-user`, `app-developer`, and `maintainer`. A Change page uses only `labkit-change`; its typed block implies page identity, type, authority, and reader defaults instead of duplicating `labkit-page`. Delivery evidence is intentionally not a documentation authority.

## Structured Changes

The change model is a small graph with chronological and component views, not a commit log.

### Change record

One accepted logical change owns one file under `docs/changes/<year>/`. Its metadata records:

```text
id: CHG-YYYYMMDD-lowercase-slug
date: YYYY-MM-DD
type: feat | fix | perf | refactor | test | docs | ci | chore
compatibility: compatible | action-required | breaking
component: component-id | old-version -> new-version
supersedes: CHG-YYYYMMDD-lowercase-slug
```

Use `component: repository` without a version arrow for a repository-wide decision such as a new build capability, a change in validation evidence or a release procedure. An App and its shared runtime can belong to one decision. In that case explain both effects together and include the actual component transitions. Independent changes keep separate records even when delivered together. A correction to an existing description retains its Change ID. Routine edits that leave behavior, compatibility and the supported procedure intact need no new history entry.

### Declare coverage in a pull request

Under `## Change coverage`, add one bullet per affected area and independent decision. Use the exact ID of a Change added or edited in this PR. Repeat the ID when one decision spans several areas. If no new record is warranted, use `no-chg - ` followed by a specific reason with at least eight letters or digits. For an unchanged historical record, explain its continued applicability in that reason.

```text
- tools: CHG-20261220-change-declarations
- ci: CHG-20261220-change-declarations
- governance: CHG-20261220-change-declarations
- tools: no-chg - Corrected spelling in an unrelated tool help example.
```

| Area | Paths that require a declaration |
| --- | --- |
| `tools` | Tools and their specifications, shared test harness and fixtures, buildfile, contract package and Python launcher scripts |
| `ci` | GitHub workflows, actions, scripts and other `.github` files outside the governance group |
| `governance` | Agent instructions at every depth, `.agents`, issue and PR templates, release notes template, support policy and the documentation, testing and release manuals |

The repository policy checks declarations on PR creation, pushes, reopening and edits. Missing areas, unknown or unchanged IDs and empty explanations block integration. An App version transition still needs its own evidence. Reviewers check that each linked decision explains the actual change and that each exclusion is justified.

### Write the record

`component` and `supersedes` may repeat when the relationship is real. File existence means the change is accepted; there is no separate status lifecycle. A change body uses this exact order:

1. Why
2. What changed
3. Impact
4. Compatibility and limits

The Why section records the problem, constraints, accepted choice, and only the rejected alternatives needed to understand that choice. The rest explains the accepted net result. It does not reproduce commits, file inventories, commands, run identifiers, or every intermediate repair. When a later Change replaces an earlier choice, it names the earlier Change in `supersedes`; the renderer adds the inverse link so the reason chain is traversable in both directions.

For each versioned component the recorded transitions form one chain starting at `new`. A release may share a date with another change, so predecessor versions determine the order. Historical records can summarize multiple steps. New transitions follow the direct step required by integration policy.

The documentation check compares every public Launcher Catalog entry, facade version and Launcher version against the end of its recorded chain, even when a PR leaves that component untouched. A missing chain, a stale endpoint or an unknown component fails the build. Register new facade version providers in the documentation inventory. When retiring a component, preserve its identifier for historical records and remove it from the live inventory. Repository, documentation and project decisions have no independent version. Review their coverage against the PR diff because a valid history cannot prove that every decision was recorded.

The renderer validates every referenced Change ID and component, builds chronological, component, and supersession views, and lowers Change ranking in default task search. A newer Change owns its `supersedes` relation; the renderer generates the inverse link, so authors do not maintain both ends. GitHub Releases remain the sole published-version summary and tag source.

## Link Responsibilities

Links express a reader transition rather than physical file proximity:

```text
Use landing -> App catalog -> current App guide -> exact API or recent Changes
Develop landing -> concept/tutorial/task -> exact API or accepted rationale
Change -> affected current guide/API and decision chain
Upgrade task -> current App guides and published GitHub Releases
Documentation map -> every current section and generated detail index
```

The Launcher and renderer share one internal semantic App route resolver. Neither surface constructs an App guide URL independently. App and package metadata derive component ownership; the renderer adds the newest related Changes to a current page and adds affected-current-documentation links to each Change whenever a current owner exists.

Keep manually authored related links only when they answer a next reader question the generated relationships cannot infer. Prefer at most five next topics. Do not repeat breadcrumbs, section navigation, complete API catalogs, or Change archives in page prose.

## App Documentation

One complete App manual is the default. It covers purpose and applicability, requirements and launch, the shortest successful workflow, inputs and outputs, calculations or protocols, programmatic use when supported, safety and privacy boundaries, recovery, limitations, and related topics. Keeping the workflow together lets a new user reach a result without navigating a documentation maze.

Split a task, concept, troubleshooting, or reference page out of the manual only when it has an independent reader goal, enough content to stand alone, and a stable reason to be linked directly. Shared framework behavior stays in developer framework docs.

A scientific or device page covers intended use, units, algorithm or protocol, implemented defaults, rationale, provenance, validation scope, limitations, and reporting requirements. Name the vendor document and revision for a device claim. Name the implementation owner for a software default. State explicitly when hardware behavior or scientific validity has not been established.

## Public API Reference

The renderer discovers public `labkit.*` functions and marked App-owned GUI-free APIs from current MATLAB source. The complete help block immediately after the declaration owns:

- supported syntax forms;
- inputs, options, fields, defaults, legal values, units, shapes, and empties;
- outputs and result fields;
- algorithms and numerical assumptions when applicable;
- errors or status-return failure behavior;
- executable examples or clearly labeled typical calls;
- related supported functions.

The command-line help and generated page share this one prose owner. The renderer adds navigation and presentation but does not invent missing API contracts.

App, family, and public-package routing is generated from launcher and package metadata. The build fails when a public item has no current reader destination. Handwritten routing tables may explain selection criteria, but they cannot be the sole discoverability source.

## Renderer Architecture

The renderer is a deterministic static compiler:

```text
Markdown + MATLAB help + launcher metadata
                              |
                        source adapters
                              |
                 validated normalized model
                              |
              semantic page-content components
                              |
                  complete temporary site
                              |
                whole-site semantic validator
                              |
                synchronized generated output
```

Source adapters parse one source contract each. The normalized model contains pages, sections, components, API symbols, Changes, versions, and search documents. Keep it as validated MATLAB structs; do not introduce a class hierarchy.

`renderLabKitDocs` is only the compiler coordinator: load the model, render narrative and API pages, generate derived indexes, write assets and search, validate the complete temporary site, and synchronize a valid result. Semantic components decide whether they apply from the normalized page contract. The coordinator does not contain page-specific route strings or stale feature switches.

The renderer keeps a small set of cohesive owners instead of one monolith or a directory of one-off fragments. `renderLabKitMarkdown` owns authored Markdown nodes; `renderLabKitApiBody` owns one exact function page; `renderLabKitApiCatalog` owns every generated current-page API table; `renderLabKitChangeContent` owns Change facts, browse views, and current/history relationships; `renderLabKitGeneratedIndexes` owns the structural map and bounded Change indexes; and `renderLabKitPage` owns the common shell. Shared filesystem, route, and text helpers remain separate only when several compiler stages consume the same contract.

The complete-site validator is part of rendering, not an optional later lint. It checks output coverage, one main landmark and level-one title, unique IDs, heading order, nonempty semantic tables, links and fragments, reachability from Home, search coverage, the documentation map, and public API discovery before any destination is synchronized. `checkLabKitDocs` adds an independent second render and byte comparison to prove determinism.

Add a renderer component only for a distinct reader-visible output contract. Extend an existing component when it already owns the semantic surface; keep local helpers local, merge proven single-consumer fragments with their owner, and do not create packages or layers that merely relocate the same branching. Every generated promise must have a model-derived assertion in the complete-site validator so a stable but incomplete build cannot be published.

Search records include title, summary, headings, audience, page type, authority, component, version, keywords, and MATLAB symbol. Search filters follow Use, Develop, Reference, and Changes. Default results prioritize current behavior; Change results remain an explicit reading mode rather than overwhelming task results. Search works on Pages and when the generated index is opened directly without a server.

## Presentation Contract

- Use semantic landmarks and one ordered heading hierarchy.
- Provide semantic landmarks, visible keyboard focus, keyboard-operable navigation, table headings, meaningful image alternatives, and sufficient contrast.
- Keep the primary reading column within a comfortable line length.
- Wrap or scroll long code, symbols, paths, and error identifiers inside their own cells. They must never overlap neighboring content.
- Stack definition terms above descriptions when the available width is too narrow for two columns.
- Break long error identifiers only at semantic delimiters when possible; otherwise keep the term independently scrollable rather than overlapping its description.
- Verify representative pages at 1440, 1024, 768, and 390 CSS pixels.
- Keep motion optional and respect reduced-motion preferences.

## Authoring Workflow

Begin with current source and tests. For an App, inspect its entrypoint, definition, user controls, state/options owner, input loader, output writer, public App APIs, scientific calculations, and focused tests. For a library, inspect its complete public surface and consumers.

Every source change receives one documentation-impact result before integration: create a current owner for a new supported surface; update the existing owner for a changed fact; retire obsolete current guidance and discovery for a removed surface; or verify that an internal change leaves behavior, public contracts, discovery, compatibility, and documented claims unchanged. This is a completeness decision, not a reason to edit prose for every refactor.

Choose the fact owner before writing. Start from the page contract. Use the reader's vocabulary and exact UI labels. Lead with the outcome, keep one goal per task or section, and split explanation or exact reference only when the child page is independently useful.

Examples under `Example:` and Markdown blocks preceded by `<!-- labkit-runnable-example -->` execute in a clean session. Use only synthetic inputs and avoid dialogs, user files, or lasting UI and filesystem side effects. Use `Typical Call:` for sketches that cannot satisfy this contract.

## Validation

Documentation validation rejects:

- missing or illegal page metadata;
- duplicate semantic IDs or output routes;
- malformed current-page or Change metadata and Change section structure;
- missing rendered outputs, duplicate HTML IDs, invalid landmarks or heading order, and empty generated tables;
- unresolved current local links or fragments and pages unreachable from documentation Home;
- missing App, family, or public-package reader destinations;
- incomplete search coverage, API catalogs, documentation-map sections, component/year indexes, or current-to-Change relationship targets;
- Launcher App-guide routes that differ from renderer output routes;
- local release-summary pages that duplicate GitHub Releases;
- Change records with missing required sections or unresolved predecessors;
- prohibited agent/migration pages;
- non-deterministic generated files.

Run the smallest focused contract first and then `buildtool docsCheck`. Render the ignored local site when presentation changed and inspect representative HTML at the required viewport widths. Repeated rendering proves determinism; focused semantic and visual evidence proves correctness.

## Related Topics

- [Documentation Home](../README.md)
- [Architecture](app-authoring/architecture.md)
- [App Development](app-authoring/app-development.md)
- [Testing](testing.md)
- [Release Process](release.md)
