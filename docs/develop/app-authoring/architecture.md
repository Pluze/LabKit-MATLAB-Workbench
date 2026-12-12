# Architecture

```labkit-page
id: develop-build-apps-architecture
type: concept
audience: app-developer
summary: Understand the repository boundaries, runtime dependencies, versions, entry points, and ownership rules that keep LabKit apps independent and maintainable.
```

[Development index](../README.md) | [Public API index](../../reference/README.md) | [LabKit Launcher](../../use/apps/labkit-core/launcher/README.md) | [Developer Tools](../tools/README.md)

LabKit is an app-first MATLAB workbench. Apps are the deliverables; `+labkit` is the small reusable foundation they share.

## From Requirement to Release

**Define the measurement.** In [ECG Print](../../use/apps/wearable/ecg-print/README.md), several samples can share a packet timestamp. Treating that timestamp as a sample clock changes the duration of a beat. The [stream import decision](../../changes/2026/CHG-20261207-ecg-stream-import.md) explains when to use the declared acquisition rate and when to use estimated sample times. A researcher must decide whether the acquisition assumptions fit the recording.

**Put the decision where it belongs.** ECG Print selects the waveform and clock for that format. The [biosignal library](../libraries/biosignal/README.md) provides reusable operations such as event alignment. The [SDK](../framework/README.md) connects actions, state, and views. A common layout saves each author from rebuilding controls and diagnostics, but a new interaction may need work in both the native and Python runtimes. Keeping a one-off method local also avoids committing every consumer to a new public API.

**Check an observable result.** The [import specification](https://github.com/Pluze/LabKit-MATLAB-Workbench/blob/main/tests/specs/apps/wearable/ecg_print/sourceFiles/EcgPrintSourceSpec.m) supplies four synthetic samples spaced 2 ms apart. The expected rate is 500 Hz. With a declared rate of 512 Hz, the expected grid changes while the four waveform values stay fixed. These expectations come from the fixture and the clock rule, independently of the reader. The test cannot establish the accuracy of a physical clock.

**Trace the impact.** The [Test Catalog](../testing.md) maps production files to the contracts they own and discovers exact test cases, including parameterized cases. Headless tests can check numbers and errors. Hidden windows exercise callbacks and exports. A reset-path launch can expose an accidental dependency on a sibling App. Use [profiling](../tools/profiling.md) to investigate slow actions. Native dialogs, device behavior, and suitability for an experiment still need direct checks.

**Review and deliver.** A task branch and linked worktree isolate the change. Local `buildtool changedFast` combines source checks, deterministic [documentation generation](../documentation.md), and selected tests. A same-repository pull request goes through review and the required CI Gate before squash integration. [Changes](../../changes/README.md) record the decision and compatibility impact. [Release preparation](../release.md) separately requires interactive validation and packages the supported targets.

### Working with Coding Agents

Maintainers set scientific requirements, approve architectural decisions, and review evidence. A coding agent can use the [repository instructions](https://github.com/Pluze/LabKit-MATLAB-Workbench/blob/main/AGENTS.md), narrower directory guidance, and [Skills](https://github.com/Pluze/LabKit-MATLAB-Workbench/tree/main/.agents/skills) to find the owner, select a test, or audit a proposed change. The instructions guide an external coding tool. Running LabKit requires no AI service.

A procedure can direct an agent to run executable checks. For example, Codecheck reports unreviewed calls into other runtimes, and integration policy checks version transitions. The [guidance validator](https://github.com/Pluze/LabKit-MATLAB-Workbench/blob/main/.github/scripts/validate_agent_skills.py) checks the structure of instructions and evaluation cases. [Behavior scenarios](https://github.com/Pluze/LabKit-MATLAB-Workbench/blob/main/.agents/skills/behavior-evals.json) describe expected and forbidden actions. Assessing an actual model requires separate observed runs. Passing structural checks says nothing about how often an agent follows the guidance.

## Project Model

```text
apps/      workflow-specific GUI apps and app-owned helpers
+labkit/   App SDK plus focused image, thermal, DTA, RHS, biosignal, Mark-10, NI-DMM, and contract facades
tests/     behavior tests, App contracts, GUI checks, shared helpers, and runner code
docs/      human-facing usage, API, architecture, and validation docs
tools/     maintainer diagnostics, deployment packagers, and report generators
.github/scripts/  repository policy and GitHub workflow helpers
.agents/skills/   repository-specific agent procedures and their automation
```

The repository root has no generic `scripts/` bucket. Keep automation beside its single consumer; promote it to a shared owner only when several stable consumers genuinely need the same operation.

Apps should remain independently launchable. The reusable library should grow only when a helper is domain-neutral, app-facing, tested, and useful beyond one workflow.

## Runtime Dependency Boundary

LabKit Apps run from Base MATLAB, their own App package, and public LabKit facades declared in their Definition requirements. App source never calls optional MathWorks Toolboxes, vendor SDKs, or secondary runtimes directly. Facades, launchers, and shipped maintainer tools otherwise run from Base MATLAB and repository-owned code. Installed local analysis workflows do not require first-use dependency downloads. Launcher installation and version downloads use the network, and device or network-source workflows retain their documented connection requirements. This keeps source checkouts, offline packages, and restored lab systems reproducible.

Public-repository `.m` source otherwise remains inside the MATLAB language runtime. It does not call Java, Python, Conda, .NET, shell commands, MEX/native libraries, or ActiveX/COM. One explicitly approved exception lets three package-private `labkit.nidmm` adapters call the end-user-installed official NI-DMM and NI System Configuration .NET runtimes. That facade checks availability, discovers local DMM aliases without opening hardware, revalidates when connecting, exposes only MATLAB-native data and opaque LabKit tokens, and never downloads, installs, bundles, or redistributes NI software. NI software absence therefore disables that hardware workflow without preventing clean LabKit installation, documentation, tests, or other Apps. The MATLAB Launcher's private packaging action is a separate, exact-file process boundary. It sends an existing data-only Package Request to the locked Python build CLI and reports the build outcome. The repository guard checks these marked and counted allowances across production source, tools, and tests.

When Base MATLAB cannot satisfy a proposed contract, that proposal stops at an architecture decision. A hardware dependency is accepted only through a separately approved focused facade and exact private adapter, not through an App fallback branch or generic dependency mechanism. A clean CI runtime without optional Toolboxes or vendor drivers exercises every driver-independent contract plus the documented unavailable-driver outcome, and focused source guards prevent concrete external entry points from spreading.

MATLAB's namespace names do not by themselves identify a Toolbox dependency. Base MATLAB includes one `backgroundPool` worker when Parallel Computing Toolbox is absent, together with explicit `parfeval(backgroundPool,...)` and `parallel.pool.PollableDataQueue` messaging. Production may use that explicit single-worker background path, but it must not open parallel pools, use parallel language constructs, or rely on Toolbox multi-worker acceleration.

## Python Distribution

MATLAB App source remains the authority for product state, scientific behavior, and workflows. The optional Python builder reads the App entry point and Definition, resolves callbacks and renderers, and translates reachable App code. Target implementations serve the public SDK and supported scientific operations. The built App runs separately from the MATLAB checkout.

```text
MATLAB App source  ──►  MATLAB Launcher  ──►  Native App
         │
         └──►  Python compiler and linker  ──►  Build manifest and payload
                                                         │
                                                         └──►  Python Launcher  ──►  Generated App
```

App code owns units, formulas, domain state, and workflow decisions. The public SDK owns layout, bindings, typed events, and the transition from state to presentation. A target implements those contracts using its own controls, graphics, and platform services. Choose a runtime when building the package. Python is the implemented alternative and can build and run without MATLAB, MATLAB Runtime, or Octave. A future backend would need its own implementations of the reachable calls and SDK behavior, plus tests for scientific outputs, failure behavior, and deployment on each supported platform.

Both entry points are in the project root. The MATLAB Launcher and native App packages use MATLAB discovery. The Python Launcher reads the same source entry points when a complete source folder is present, or reads the generated bundle manifest for a prebuilt install. The CLI, both Launchers, and Release workflow share the same Python compiler, linker, dependency locks, archive builder, and provenance. The standalone Python Launcher selects an official release asset, checks its digest and manifest, and retains the prior selection if the update fails. A directory with a build manifest opens its compiled payload directly.

Follow the [Python deployment source contract](python-deployment.md) to check declarations, reachable calls, facade requirements, assets, and the chosen dependency profile before building. Validate the delivered package with the App workflow and scientific reference inputs.

## Version Ownership

Facade and App compatibility is expressed by the existing version metadata and dependency-requirement components. Saved-data schemas keep explicit numeric versions only inside their persistence and migration contracts. Change records preserve direct component transitions, and GitHub Releases summarize published LabKit versions.

Architecture concepts themselves are versionless. Packages, folders, files, functions, classes, type tags, protocol names, tests, and current manuals use stable semantic names. An incompatible redesign replaces the owning contract and updates version metadata; it does not create a second version-named architecture.

## Runtime Entrypoints

Users normally start with:

```matlab
labkit_launcher
```

The launcher discovers public `apps/**/labkit_*_app.m` entry points. Public app command names are stable user entry points, for example `labkit_CIC_app`, `labkit_DICPreprocess_app`, `labkit_ECGPrint_app`, and `labkit_RHSPreview_app`.

Source checkouts may also keep local private apps under an ignored `private_apps/apps/` workspace or roots named by `LABKIT_PRIVATE_APP_ROOTS`. Any developer can create that local workspace for their own private apps. The launcher can list and launch those apps with `Visibility` set to `private`, but public releases and CI checks cover only the public `apps/` tree. Keep each private workspace as a separate private Git repository rather than mixing private app files into the public repo history. The public structure guide is [private-apps.md](../private-apps.md); private app documentation belongs in the private workspace.

A GUI-free private discovery boundary scans App entry points, activates their paths, and invokes a selected entry only after revalidating its owning folder. The Launcher, documentation catalog, and plot-to-App handoffs share that boundary without acquiring a Launcher window. The standalone launcher keeps installation and repair self-contained so users can recover a damaged zip install even if packages, apps, docs, or scripts have been deleted. MATLAB desktop project metadata belongs to each developer's local workspace.

Tools under `tools/` are source-checkout support utilities rather than app runtime APIs. The launcher may call a small, explicit subset for maintenance and deployment actions, such as profiling a selected app or packaging a single app for offline deployment. Single-app deployment packages include the launcher and only those launcher-needed tool folders, not the whole source checkout. Direct syntax, options, outputs, and artifact behavior are documented in [Developer Tools](../tools/README.md).

## Ownership Boundaries

| Area | Owns |
| --- | --- |
| App entry point | Public launch name delegated to one runtime definition, including lightweight requirements/version/debug requests. |
| App package | App definition, workflow state, command handlers, presenters, calculations, summaries, exports, and app-local helpers. |
| `labkit.app` | App definition and launch, semantic layout and view snapshots, typed events, callback capabilities, runtime source lists, diagnostics, interactions, and private native runtime lifecycle. |
| `labkit.image` | GUI-free image file IO, display normalization, resizing, mean filtering, and basic enhancement primitives. |
| `labkit.thermal` | GUI-free thermal source-file parsing, raw thermal matrices, embedded calibration metadata, raw-to-temperature conversion, and thermal colormap rendering. |
| `labkit.dta` | GUI-free Gamry DTA discovery, loading, parsed curves, and pulse helpers. |
| `labkit.biosignal` | GUI-free recording import, channel extraction, filtering, events, segments, templates, and measurements. |
| `labkit.rhs` | GUI-free Intan RHS discovery, header parsing, block indexing, and lazy waveform window reads. |
| `labkit.mark10` | GUI-free Mark-10 discovery, connection, sampling, settings, and verified device-zero operations. |
| `labkit.nidmm` | GUI-free NI-DMM runtime diagnostics, connection, voltage/current/resistance/diode configuration, and hardware-buffered sampling. |
| `labkit.contract` | MATLAB-native semantic-version metadata, requirement parsing, compatibility checks, and assertions. |

Apps own experiment-specific vocabulary, thresholds, protocol roles, plots, result schemas, export formats, alerts, and log wording. Reusable facades own domain-neutral mechanics that multiple apps can share.

## App Package Shape

The target app shape is workflow-first. Each app keeps one MATLAB package under its app folder:

```text
apps/<family>/<app_slug>/labkit_<AppName>_app.m
apps/<family>/<app_slug>/+<app_slug>/definition.m
apps/<family>/<app_slug>/+<app_slug>/+workbench/buildLayout.m
```

Those three files are a complete static App. Add only the capabilities the product needs:

```text
createState.m                                 optional App-specific runtime state creation
refreshState.m                                optional reconstruction after source-list edits
+workbench/present.m                        dynamic snapshot assembly
+<workflowCapability>/layoutSection.m       feature-owned controls
+<workflowCapability>/present.m             feature-owned snapshot fragment
+<workflowCapability>/draw.m                feature-owned plot renderer
```

`definition.m` is the single product contract. It owns identity, display metadata, App version, facade requirements, layout, and references to any optional capabilities. Runtime state is opaque to the framework. Do not add a project schema unless the App itself has an explicit continuation format, and even then keep that archive outside the framework contract. Do not add separate `requirements.m`, `version.m`, generic `+appLifecycle` or `+appState` packages, or per-version migration files.

Add workflow packages only when the App has that user-facing capability:

```text
+sourceFiles/     choosing, reading, validating, and previewing source data
+analysisRun/     collecting options, computing results, and showing results
+resultFiles/     choosing output folders, writing files, and summarizing exports
+cropGeometry/    app-owned crop geometry operations
+thermalFrames/   app-owned thermal frame queues and display choices
```

Create only the packages the app needs. Names should describe a workflow or domain capability that changes together, not a broad technical phase. Avoid generic `+actions`, `+renderers`, `+ops`, `+io`, `+ui`, `+userInterface`, `+view`, `+export`, `+helpers`, and `+utils` packages for new app code. Avoid fixed `+app` namespaces, family-level `private/` helpers, `*Workflow.m` string dispatchers, and `+core/dispatch.m` routers.

## App SDK Boundary

App GUIs use the explicit `labkit.app` SDK:

| Layer | App-facing API |
| --- | --- |
| Definition | `labkit.app.Definition` owns identity, optional facade requirements, opaque state callbacks, workbench, presentation, and launch. |
| Layout | `labkit.app.layout.*` owns semantic controls, containers, workspace pages, direct callbacks, bindings, and plot renderers. |
| View | `labkit.app.view.Snapshot` owns complete derived visible state and prepared renderer models. |
| Callback boundary | Typed `labkit.app.event.*` values and sealed, specifically named `labkit.app.CallbackContext` operations. |
| Optional contracts | `labkit.app.source.*`, `interaction.*`, and `dialog.*`. |

Reusable facades publish MATLAB-native contract versions through their `version()` APIs. Apps declare ranges only for additional facades they call; the `labkit.app` foundation is implicit in `Definition` and needs no self-requirement. `labkit.contract` checks declared ranges in tests and at launch. This is a same-repo maintenance guardrail; routine users still update LabKit as one repository.

Apps publish `AppVersion` and `Updated` metadata from the same definition for the launcher and window title. App versions are not dependency constraints and do not belong in `labkit.contract`. Project guardrails check `X.Y.Z` format and require versioned code changes to increase the corresponding definition, launcher, or facade version. The [release guide](../release.md) explains how to select and publish the next version.

Image workflows may use `labkit.image` for generic image file filters, source image reads, display-name normalization, RGB double conversion, preview-size fitting, mean filtering, basic enhancement primitives, and image writes. Apps still own processing step semantics, ROI/background policy, matching formulas, crop geometry, focus-stack algorithms, DIC behavior, export schemas, and user workflow text.

Thermal workflows may use `labkit.thermal` for radiometric source reads, embedded calibration metadata, raw thermal matrices, Celsius conversion, and linear thermal palette rendering. Apps still own file queues, display-range defaults, log/gamma display-mapping controls, export manifests, colorbar placement, overlay-removal workflow wording, measurements, and user-facing decisions. Generic image IO and filters stay in `labkit.image`; thermal file parsing and raw-to-temperature mechanics stay in `labkit.thermal`.

`definition.m` returns the app runtime contract. Layout nodes own concrete callbacks and renderers, so Apps maintain no parallel registries. The compiled definition resolves declared callbacks and supplies one interaction declaration list to the native adapter. The framework builds the shell and owns the transactional event queue, resources, diagnostics, and private native adapter. The diagnostic event stream owns bounded live history; the viewer projects its snapshots, while the journal owns durable writing and degradation transitions.

`+workbench/buildLayout.m` should read as the product's user workflow. Capability packages own their controls, state transitions, prepared view models, rendering, alerts, and wording. `+workbench/present.m` extracts exact state inputs and composes those feature fragments; it is not a second monolithic implementation of the App.

### The state funnel

The runtime commits one App-owned scalar struct. Common Apps may choose `project` and `session` fields, but the SDK reserves no field names or durable schema. The value is a transaction envelope, not the App's domain model. Keep it at the edge:

```text
layout signal
    -> capability action(applicationState, event, callbackContext)
        -> calculation(exact scientific inputs)
        -> writer(exact result and destination inputs)

runtime presentation
    -> workbench.present(applicationState)
        -> capability.present(exact visible inputs)
            -> renderer(axes, prepared model)
```

Runtime callbacks, `workbench.present`, and App-local workflow continuations coordinate the complete state envelope when a transition needs both project and session updates. This includes callbacks posted through `CallbackContext.postEvent`. `CreateState` creates the envelope; lower-level state builders, feature presenters, renderers, calculations, and writers receive their named inputs. Complete state is named `applicationState` at an orchestration boundary so its role is explicit. Layout callbacks expose their typed event and `callbackContext` when their declared signature requires them; presenters receive state only.

Do not introduce a second App object, service bag, callback registry, or feature-wide context type to hide these inputs. If a calculation needs five scientific values, list those five values. If several always travel together and form a stable app-owned concept, give that concept a semantic struct and validate it at its owner.

## Reusable Extraction Rule

A helper may move into `+labkit` only when all of these are true:

- It can be named without experiment-specific vocabulary.
- It does not encode app-specific units, thresholds, plots, result columns, or export schemas.
- It does not read or mutate app state.
- It is independently testable.
- At least two real apps use it, or one facade clearly needs it.
- It makes the app-facing API clearer rather than broader and vaguer.

If those conditions are not met, keep the helper app-local.

## Extraction Quality

Line budgets are maintainability backstops, not architecture goals. A smaller file is only better when the responsibilities are clearer.

Extracted helpers should own a coherent behavior contract: a stable data shape, an explicit side effect, a GUI-free calculation, an export boundary, a display model, or a reusable app-facing framework mechanism. Trivial label formatters, single boolean checks, constant lists, and one-call facade wrappers can remain local, nested, or inline when that makes the workflow easier to follow.

There is no minimum useful helper length. Small public facades, factories, filters, defaults, and test-facing helpers are valid when the name protects a real contract. Conversely, a long extracted helper is not reusable merely because it moved out of `run.m`; it must improve ownership, testability, or the app-facing API. When reviewing helper organization, prefer evidence from the helper's boundary role, call sites, tests, side effects, and ownership over raw line count.

## Validation Boundary

[Impact-based routing](../../changes/2026/CHG-20261207-validation-impact-routing.md) selects MATLAB, Python, and documentation work separately. A reader change can select the Apps that declare that library. Python selection follows linked code and declared dependencies. A bounded change can run a focused set of jobs. Unknown impact expands CI coverage, and missing required test evidence fails validation. Clean Base MATLAB jobs check dependency and version boundaries. Python checks exercise the selected build and available archive workflows.

After integration, the main workflow can reuse the PR’s Python verification only when an unexpired record ties a successful run to the accepted PR, base commit, and identical file tree. Otherwise it schedules fresh Python checks. The [testing guide](../testing.md) details target coverage, evidence retention, and manual checks. Confidence in a calculation still depends on the reference values, assertions, and operating conditions covered.
