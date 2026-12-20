# LabKit App SDK

```labkit-page
id: develop-framework
type: task
audience: app-developer
summary: Understand the labkit.app lifecycle, layout, transactions, execution, source lists, diagnostics, and other domain-neutral App SDK responsibilities.
```

`labkit.app` is the MATLAB App SDK above LabKit's GUI-free domain libraries. Apps own scientific workflow, calculations, units, wording, plots, and exports. The SDK owns semantic layout, transactions, execution queues, lifecycle, runtime source lists, diagnostics, dialogs, resources, and native components.

The native workbench uses a single light appearance, a product header, a data sidebar and visible page buttons in both panes. Workspace buttons occupy a row below the header and wrap into additional rows as the workspace narrows. With `LinkedPages=true`, selecting a left control tab also selects the corresponding workspace page in declaration order. The sidebar buttons then switch both panes together. An optional `HeaderAction` on `layout.workbench` places an existing semantic button in the header and routes it through the usual App transaction. Workspace pages can declare `Heading` and `Note` for a page heading and a short footer. A `statusPanel` can use `Presentation="label"` for a short summary or `Presentation="note"` for explanatory text. Multi-file lists provide Select all, removal and clearing alongside the standard source import actions.

## Desktop controls and navigation

Use a filled header action for the main task. A tinted button marks the current page or plot view. When a row cannot hold all workspace pages, the workbench balances the columns across the available rows. Four pages that fit three across use two rows of two. Long navigation labels can wrap within a button. When the first file panel repeats its section title, the file label supplies the heading. `plotArea` displays `ViewModes` as direct buttons. Keep dynamic data choices such as channels and file names in selection fields.

The visual hierarchy uses 20 logical units for App titles, 16 for section headings, 14 for ordinary buttons, 13 for form text and 12 for notes. This hierarchy draws on [Apple’s platform typography guidance](https://developer.apple.com/design/human-interface-guidelines/typography) and the [Material 3 type scale](https://developer.android.com/develop/ui/compose/designsystems/material3). Font metrics depend on the host. Plot typography remains under App control.

The workbench reserves 48 logical layout units for page buttons, header actions, form rows and slider rows. Adjacent action buttons have an eight-unit gap. File panels reserve space for the taller rows. A native slider thumb, checkbox glyph or table cell may have a smaller hit area than its row.

Use a visible action for essential operations. Keep keyboard access and pair precise sliders with numeric entry in the same units. Give important instructions beside controls so a user can see them without hovering. Test the shortest supported window and both splitter extremes with a real screen before claiming device suitability.

These desktop defaults draw on [Apple button guidance](https://developer.apple.com/design/human-interface-guidelines/buttons), [Apple gesture guidance](https://developer.apple.com/design/human-interface-guidelines/gestures) and [Android touch target guidance](https://developer.android.com/codelabs/jetpack-compose-accessibility). Apple points and Android density-independent pixels are platform measurements. Actual desktop hit areas depend on scaling, the window system and native widgets.

## Start Here

| Goal | Documentation |
| --- | --- |
| Build or refactor an App | [Build a Complete App](../app-authoring/complete-app.md) |
| Understand ownership boundaries | [Architecture](../app-authoring/architecture.md) |
| Declare compatible LabKit modules | [Compatibility contracts](compatibility/contracts.md) |
| Look up exact MATLAB syntax | [Public API reference](../../reference/README.md) |
| Browse the App SDK API by capability | [App SDK API](app-sdk-api.md) |
| Validate framework or GUI changes | [Testing](../testing.md) |

Python builds use the same plot-area declarations for mouse-wheel directions, editing instructions, and requested auxiliary plot windows. The Python Session Log shows retained events, filters by minimum severity, and lets users enable TRACE for workbench action and presentation timing. Its event history stays in the current session. The Python workbench renders the current workspace plots or a selected set of plots to a clipboard image without changing the selected workspace page. **Open axes in new figure** keeps an editable copy of a single-ruler plot available after the source App closes. **Plot diagnostics > Profile Studio handoff** records timing in the session log when the archive includes Figure Studio. Compare the extracted archive with the MATLAB App when validating the target. [Python deployment](../app-authoring/python-deployment.md)

Sidebar sections can be resized as soon as a task page opens. Drag anywhere in the strip between two sections, including its short center grip. Each page keeps its own section sizes when you switch tasks.

## SDK Map

The required path has three concepts:

| API | Purpose |
| --- | --- |
| `labkit.app.Definition` | App identity, lifecycle callbacks, layout, and launch |
| `labkit.app.layout.*` | Semantic inputs, displays, containers, and workbench structure |
| `labkit.app.view.Snapshot` | Derived visible state and App-owned rendering |

Read an App in this order: `definition.m` shows its complete contract, `+workbench/buildLayout.m` shows the user workflow, and its capability packages show the controls, state transitions, presentation, and rendering owned by each feature. App-specific state construction and reconstruction stay inside that App.

Layout controls bind directly to named App callbacks, and plot areas bind directly to their renderer. Apps do not maintain handler, renderer, or capability registries. Runtime-injected values are `labkit.app.CallbackContext` and typed `labkit.app.event.*` payloads. Callbacks name those boundary values explicitly and delegate domain work through narrow inputs.

Optional capabilities are grouped by purpose:

| Package | Purpose |
| --- | --- |
| `labkit.app.event.*` | Typed callback payloads |
| `labkit.app.interaction.*` | Managed plot gestures with direct callbacks |
| `labkit.app.plot.*` | Domain-neutral axes redraw, message, fit, and annotation mechanics |
| `labkit.app.source.*` | Live file-list source values |
| `labkit.app.dialog.*` | Explicit dialog outcomes |
| `labkit.app.CallbackContext` | Runtime operations available inside callbacks |

## Smallest App

<!-- labkit-runnable-example -->
```matlab
workbench = labkit.app.layout.workbench({ ...
    labkit.app.layout.field("instructions", Label="Instructions", ...
        Kind="readonly", Value="Prepare the sample before acquisition.")});
app = labkit.app.Definition( ...
    Entrypoint="labkit_Example_app", AppId="example", ...
    Title="Example", Family="Examples", ...
    AppVersion="1.0.0", Updated="2026-07-19", ...
    Workbench=workbench);
```

Put this declaration in the App's `definition` function and return `app`; the entrypoint calls `definition().launch(...)`. A static App needs no state or callbacks. Add `CreateState` when introducing bound controls, and supply the fields those bindings use. Definition compiles the immutable semantic graph, validates direct callback and renderer signatures, and checks every declared LabKit facade version before creating a figure and building one private native platform plan.

## Paved Road

- Bind controls to dotted paths in the App's own in-memory state. The SDK does not reserve root field names or define a project/session schema.
- Keep ordinary actions on the framework's consistent single-line native button rhythm. A readonly `field` renders as compact, selectable text inside a fully inset native border; it automatically wraps and adjusts to the available width. Apps do not declare line counts or a separate message type. Dividers belong between resizable sections, not after the final section. A one-pixel line and a short grip mark a 24-pixel drag target. A drag starts from the current panel size wherever you press within the strip; releasing a divider or pressing Escape restores the window's input callbacks.
- Give every editable semantic surface one declared behavior owner before launch: editable fields, ranges, and sliders use `Bind` or `OnValueChanged`; file lists require `Bind`; plot view modes require `OnValueChanged`; and editable table columns require `OnCellEdited`. Workspace page callbacks require named pages. Binding and callback changes use the same validation and rollback behavior.
- Use `labkit.app.layout.fileList` for live file records and selection. Multi-file collections use native multi-selection; a semantic single-file slot declares `MaxFiles=1` and single selection. The chooser and filename each occupy the full row. Its compact path surface wraps the complete filename in selectable text and exposes the complete absolute path as hover text. File buttons describe only files because folder and recursive-tree acquisition have separate controls. Set `AllowDuplicatePaths=true` only when separate workflow tasks may share one resolved path, and present row-level workflow state with `Snapshot.fileItemStatuses`. For content formats that cannot be distinguished by filename extension, declare a pure batch `PathFilter` and a reader-facing `PathFilterDescription`. The runtime applies the predicate only to newly proposed files, omits rejected paths before source records are created, and reports aggregate kept/filtered counts without exposing filenames. Unhandled validation or parsing failures from file-panel actions roll back transactionally and appear in an alert rather than only in callback output. Source changes invoke the App's optional state refresh; Apps do not mirror choose, remove, clear, or selection UI events.
- Give every scientific or workflow action an App-owned `Tooltip`. The framework guarantees a nonempty label-based fallback, while repository guardrails require tracked Apps to explain the action instead of repeating its visible label. Auxiliary file-list buttons derive hover text from their visible labels.
- Give a potentially long action a concise App-owned `BusyMessage`. Runtime rejects reentrant action input as soon as the action starts, but delays visible busy feedback briefly so quick actions do not flash the pointer, title, or disabled controls. Hidden windows retain busy input gating without forcing progress repaints. If work outlives that delay, Runtime freezes mutable leaf inputs while leaving tabs, panels, plots, and the last committed view visible until the next view is ready. Paired sliders put the number field above a full-width track so operators can also type an exact value. Slider drag stays native-local until release; rapid paired-spinner edits latest-wins coalesce before one commit. These direct-manipulation commits do not show action-style busy feedback and therefore remain free of unbounded or potentially long IO/calculation, export, waiting, and per-adjustment logs. They may perform one bounded current preview or automatic refresh; a navigation control may perform one bounded current-record or current-window preview read. User-facing `info`, `warning`, or failure logs emitted during an explicit action update the visible stage; Apps do not create progress windows.
- Rebuild transient data in `RefreshState` and read source paths with `labkit.app.source.paths`. The bound source collection owns live file identities; reconciliation derives replacements from that collection without a separate mutable source store. Replacing one role preserves other roles and the identities of retained paths, including distinct entries for permitted duplicate paths.
- Use `context.postEvent(eventId,updateState)` when a timer, device driver, network stream, monitor, or dashboard needs to publish fresh App state. Runtime coalesces pending posts with the same semantic ID, runs the latest update as a normal validated transaction after any active transaction has completed, and ignores posts after close. Posted stream refreshes do not activate the user-action busy pointer or disable controls.
- Return only derived view state from `labkit.app.view.Snapshot`; runtime supplies layout defaults, bindings, file state, log text, and status text. Use `Snapshot.text` on a slider when a selector changes that slider's parameter meaning or unit; the operation updates the visible label without changing the numeric value.
- Snapshot fragments are immutable: `include` leaves both inputs unchanged and rejects repeated operations of the same kind for one target. Different operation kinds may address the same target; heterogeneous renderer models and empty array shapes remain App-owned values.
- Give short `statusPanel` summaries an explicit `Lines` hint so the native layout reserves detail height only for genuinely multiline content.
- Use `labkit.app.layout.dataTable` with `labkit.app.event.TableCellEdit` and `labkit.app.event.TableCellSelection`; Apps never decode native events.
- Use `labkit.app.layout.plotArea` and a fixed `renderer(axesById,model)` callback. `axesById` is always a named struct, even when the plot area declares only one axis.
- Pass a transient `ViewRevision` to `Snapshot.renderPlot` for every plot whose data domain can change. The adapter preserves user zoom while the revision is unchanged and accepts renderer-fitted limits once when it changes. Change the revision for a new source/result, selected coordinate or unit/scale transformation, analysis result that changes the plotted domain, or an explicit fit/reset action. Keep it unchanged for line, marker, palette, grid, legend, annotation-visibility, and other display-only changes. Image plots also change it when image identity, dimensions, orientation, or crop changes, but not for same-size frame navigation or overlay editing. Live plots use an App-owned rolling/out-of-view policy rather than changing the revision for every sample. Semantic text revisions may contain App-owned IDs and choices, never source paths.
- Pass one workspace node or a row cell array of vertically arranged nodes to `workspace.page`; growable tables and plots share the available page height without an App-authored wrapper section.
- Use `layout.group(..., Title="...")` for a nested reader-facing control boundary inside a section; leave `Title` blank for arrangement-only groups.
- A control tab containing one growable file list, table, log, status, or plot surface fills the available tab height. Tabs with longer mixed content remain scrollable.
- Declare editable overlays with `labkit.app.interaction.*` on the plot area; supply their current values with same-named Snapshot methods.
- Open `anchorPath` editors order a new point by the nearest location on the visible path: points beyond the start prepend, points beyond the end append, and interior points insert into the owning curve segment. Zoom does not change that ordering decision.
- For a managed rectangle with `OnBackgroundPressed`, an un-dragged click anywhere on its plot—including inside the rectangle—uses that point callback; dragging the rectangle still uses its change callback.
- A `pointSlots` editor distinguishes gestures by their starting location: drag a point or its supplied hit region to move it, drag empty plot space to marquee-select several points, and drag any selected point to move the selected group. Use `OnSelectionChanged` to store selected indices and `OnBackgroundPressed` for a plain empty-space click such as placing copied items.
- Use `labkit.app.plot.clearAxes`, `showMessage`, and `fitAxesToGraphics` for renderer mechanics; `EqualDataUnits=true` makes a one-time fitted equal-scale view from the settled native axes allocation without dispatching pending UI callbacks, without changing the allocation or locking later zoom. Apps still decide message wording and viewport policy.
- Write App result files directly through the App-owned export capability. Any manifest or task archive is an App contract, not an SDK object.

Runtime validates candidate state and the complete view snapshot before publishing either. The private MATLAB adapter maps semantic IDs to native components, skips unchanged native property writes, reuses direct associations between controls and their labels, preserves plot viewports, normalizes native event differences, and never exposes component registries to Apps. If a native property rejects an otherwise validated operation, the causal diagnostic identifies both the semantic target and operation kind before preserving the original MATLAB error.

Use a text status panel for selectable instructions and operation feedback. The native body wraps at the shared readout font size and reserves space for its current content. Give a heading to messages that need context, such as an applied calibration or the last export.

Normal App launches show the completed native window. Official GUI validation uses the same launch path with a framework-owned visibility policy: `hidden` keeps the final window off screen and `minimized` minimizes it after startup. Tests therefore exercise real controls without individual Apps or test methods having to hide the window after launch.

## File previews

After adding files, choose **Preview** in the file panel header. A collection shows the first selected row, or the first row if none is selected. Choose **List** to select another row. A single-file input offers **Name** to restore the selectable filename. Clicking the preview also returns to the previous view. These actions preserve the source records and selection. The panel reads the source on demand and keeps preview data out of App state.

- Single-frame PNG, JPEG, GIF, BMP and TIFF images up to 16 megapixels can show a thumbnail when supported by the runtime decoder. Larger and multi-frame images show dimensions and frame count when available.
- The panel samples an 8 KiB prefix for other formats. For simple numeric rows it plots up to 80 consecutive values from column two, or column one for a single series. The small trace uses row order and its own vertical scale. It requires at least four samples and can skip one heading. Use the App for calibrated plots and analysis.
- Text can show the first nonempty line. Recognized MAT, HDF5, PDF, RIFF, ZIP and gzip signatures identify the container. Other binary files show their name and byte count. Missing or unreadable sources remain selectable.
- **Similar names** counts entries with the same extension and stem after removing trailing digits. This estimate never merges files or changes grouping in the App.

## Built-in App Tools

The axes toolbar's **Restore View** fits the current plotted data by returning X and every Y axis to automatic limits, including both rulers of a dual-Y plot. This works after custom wheel zoom in App plots, auxiliary plot windows, and editable plot popouts. It fits current data rather than restoring an earlier App-specified range; other plots keep their viewports.

Click **LabKit ▾** in the upper-left corner of the App to open its tools menu.

- **Copy Main Plots** copies the active workspace page as one image, retaining its plot arrangement, current viewports, legends, colorbars, and both Y axes. Nested tabs contribute only their selected page. An empty workspace reports that no plots are available.
- **Copy Current Interface** copies the current App window, including controls and the selected tabs, as one image. It captures the interface through MATLAB `exportapp`; it does not attempt to treat UI containers as plotting axes.
- **Diagnostics** opens the App-named Session Log for the current launch. Its only filter selects the minimum visible severity. Manual TRACE capture adds detailed presentation stages from that point forward; it never starts automatically after an error.

Right-click a plot for **Copy this plot**, **Send this plot to Studio**, or **Open axes in new figure**. **Copy selected plots...** offers an explicit selection across workspace pages and assembles those plots in a grid without changing the selected tabs. Editable standalone popouts support one Y axis; dual-Y plots direct users to image copying or Studio so the right ruler is not silently lost. These clipboard actions produce raster images; use the owning App's result exports for numeric data and Figure Studio for editable figures. Hidden tabs may contain plots that the App has not computed yet, so inspect the selected plots before reporting them.

**Plot diagnostics > Profile Studio handoff** repeats the selected plot transfer with the MATLAB profiler and writes the existing profiling tool's report. Ordinary transfers already record discovery, launch, native construction, initial state, and first presentation durations in the source and destination session journals; select Debug in the Session Log to inspect timing records. The source action shows a busy pointer and rejects duplicate transfer clicks until it finishes. Profiling adds overhead and should be used to locate costs, while ordinary repeated transfers measure user latency. MATLAB still performs UI construction on its client event loop.

Clipboard access and complete-interface capture require a graphics-enabled local MATLAB session. Some batch configurations, including R2022b, reject these native operations even when hidden App controls can be constructed. The operation failure remains in the Session Log; use a display-enabled MATLAB session for copying. This does not change App-owned numeric or figure file exports.

The SDK has no task archive, save/load callbacks, dirty tracking, recovery files, or generic continuation workflow. Apps that genuinely support pausing and continuing work own explicit controls and their complete JSON, CSV, or MAT snapshot format.

Each MATLAB App session keeps its persistent structured journal beneath `artifacts/logs/sessions/` in the active LabKit installation. New folder names include the App ID, UTC start time, and a unique suffix. `manifest.json` identifies the App and framework versions, MATLAB release, lifecycle state, timestamps, retained segments, and degradation counters; `events-*.jsonl` contains the canonical correlated event records. These files are the direct diagnostic and usage-history interface for maintainers and analysis agents; there is no separate diagnostic ZIP or App-state snapshot. Retention limits may remove older closed sessions from this folder; the current and other active sessions are protected. Copy journals outside the generated-artifact root when they must be retained independently of these limits. Releases that previously wrote session journals beneath MATLAB's `prefdir/LabKit/logs/` leave those existing files unchanged. See the [runtime contract](runtime.md) for buffering and retention behavior.

Before Runtime enters an App callback it durably closes and reopens the active journal segment after writing the root operation start. Immediately before native presentation, Runtime writes a durable presentation-start checkpoint. It does not emit a breadcrumb for each state update, validation, commit, or rollback cleanup. If MATLAB hangs, the newest operation without a terminal event identifies the last entered stage on the next launch.

These actions are framework-owned native behavior. Apps do not declare menu items or implement clipboard or session-log integration.

App callbacks use `CallbackContext.inform` for successful or neutral information and reserve `CallbackContext.alert` for blocking problems. The two capabilities map explicitly to native information and error icons.

Framework concepts and source names are versionless. Compatibility belongs to `labkit.app.version`; any task-archive version belongs to the App that defines that archive. Runtime has no project document identity or dirty state.

## Related Topics

- [App catalog](../../use/apps/README.md)
- [App development](../app-authoring/app-development.md)
- [Changes](../../changes/README.md)
