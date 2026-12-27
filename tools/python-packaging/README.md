# LabKit Python packaging

The Python packager builds selected LabKit Apps from MATLAB source using
a shared compiler and Qt runtime. See the
[workflow catalog](coverage/workflow_apps.tsv) for the Apps covered by
automated workflow checks. A successful build alone does not establish
workflow parity. Unsupported source reports a build diagnostic. Private
App discovery is supported, with compatibility exercised using a
synthetic external App.

## Build a generic package

The archive root provides the launchers, README and manifest. The Python project under `app/` holds the shared runtime in `labkit/` and one folder per App under `apps/`. Each App folder owns its generated module, declaration and referenced assets. A portable archive carries its dependency project and lock at that Python project root. A Runtime archive puts its interpreter and installed dependencies in `app/runtime/`. Use the archive's root launcher to open either form.

Before running the build or validation commands in this manual, initialize
a temporary build environment once per shell session. This keeps uv's
environment and Python bytecode out of the source tree.

```sh
export UV_PROJECT_ENVIRONMENT="$(mktemp -d "${TMPDIR:-/tmp}/labkit-python-build.XXXXXX")/venv"
export PYTHONDONTWRITEBYTECODE=1
```

From the repository root, build Chrono Overlay directly from MATLAB source
without invoking MATLAB or supplying an exported plan:

```sh
uv run --project tools/python-packaging --locked python tools/python-packaging/package_labkit_app.py --app-root apps/electrochem/chrono_overlay
```

The same commands work from an extracted LabKit source archive created by
`git archive`. The archive records the LabKit revision used in build
manifests and can be built on a machine without Git.

To build the public Apps in the standard release, use the same catalog
selection as the release builder:

```sh
uv run --project tools/python-packaging --locked python tools/python-packaging/package_labkit_app.py --verified
```

Add `--with-runtime` for a host-matched embedded runtime on a supported host.

Use repeatable `--app COMMAND` options to select the same entrypoint names
used by the MATLAB Launcher. For example:

```sh
uv run --project tools/python-packaging --locked python tools/python-packaging/package_labkit_app.py --app labkit_CIC_app --app labkit_CSC_app
```

Use `--list-apps` with the same root options to see discoverable App
commands. Duplicate commands appear once with an `ambiguous` marker.
Listing neither executes App source nor reports compiler compatibility.

Add `--check-source` to a source selection to run the same declaration
extraction, translation, and linking checks as the builder without writing
an archive. Success prints a JSON object mapping each App ID to its linked
function count. An unsupported construct or unresolved call produces a
diagnostic and a nonzero exit status. The check also verifies required package
files and dependency groups against the target lock. Select `--mat-objects`
when checking the MAT object profile. Use the packaged workflow tests for
installed dependency, runtime, and deployment verification. The build also
checks declared facade version ranges against the checkout's MATLAB version
metadata. Target support for the reachable calls is checked by the linker.

Add `--each` for one independent compatibility report per explicitly selected
App. The MATLAB Launcher performs this check before building its combined ZIP.
After extracting a successful archive, use the root Launcher with `--check`
and open the App from that same root to verify startup and workflow behavior.
For an embedded Runtime, the builder checks that uv's download catalog
contains the exact Python build selected by the target profile. If the
installed uv catalog lacks it, the builder uses the release-tested uv
from its tool cache. Preparing that tool for the first time may require
internet access.

Use one entrypoint on both targets. A direct Definition launch can also
consume a two-output request adapter that separates initial data from
ordinary launch arguments. The compiler checks the entrypoint body and
links the adapter from the source call. Unsupported launch logic fails
Preflight.

In a workbench event callback, `assignin("base", "variableName", value)`
exports a local result to the MATLAB workspace. Python prompts for a MAT
file containing that same variable. Cancelling stops the event before its
success notification. Use a fixed literal name and a data value supported
by the MAT writer. Dynamic names and caller workspaces fail Preflight.
Keep the entire App off the target if it needs unsupported capabilities.

The Python target supports Parula. The literal file capability probe for
Parula resolves to present. Other file queries keep their path semantics.

The source linker includes the geometry group for polygon operations
(Shapely) and the mat group for sparse matrices, nonsingular real double sparse square left division with dense right-hand sides and iterative solves
(SciPy). The runtime supports planar polygons with holes, threshold
incomplete Cholesky, preconditioned CG and BiCGSTAB. Only the linked
signatures are supported. Polygon boundary ordering, iterative rounding
and runtime cost can differ across platforms.

Preflight checks the declared product workflow. A successful link establishes
source compatibility only. Verify runtime behavior and compare scientific
outputs against native results before claiming workflow equivalence.

To request one ZIP containing every public App in the checkout, select
`--all-public` instead of individual App commands. This selection checks the
entire public tree and fails before writing an archive if any App cannot be
linked for the chosen target. To assemble the full public source package
with the current device, MATLAB-object, and video groups, run:

```sh
uv run --project tools/python-packaging --locked python tools/python-packaging/package_labkit_app.py --all-public --mat-objects
```

This is the uv-managed source form that includes Video Marker. Its CI
smoke test checks the extracted archive, then opens and closes every
included App with hidden Qt windows. Use the App workflow tests for
scientific and interaction coverage. Run the catalog-backed
`--verified --with-runtime` selection when building the embedded release form.

For an independent check of every public App, use:

```sh
uv run --project tools/python-packaging --locked python tools/python-packaging/package_labkit_app.py --check-source --all-public --mat-objects
```

The command emits one JSON record per App in command order and exits with
status 1 if any App fails. Each record contains a linked function count or a
diagnostic. Source-located diagnostics also include separate `phase` and
`location` fields for automation. Diagnostics for unsupported calls and
unresolved function handles also provide a `symbol` and a stable `code`,
such as `unlinked-call`, `matlab-workspace-required`, or
`unresolved-function-handle`. Use each `Name=Value` key once per call.
For `duplicate-named-option`, keep a single value for the reported key.
For invalid Definition, layout, or interaction options, use the reported
constructor and source line to locate the rejected declaration.
For `app-source-root`, compare the reported counts with the required one
entrypoint and one immediate package `definition.m`. For
`invalid-app-entrypoint`, use the command shown in `symbol` as the primary
function and the Definition entrypoint. For an unresolved function handle, check that
the named function exists in the declaration's scope. Use its qualified
package name when it is defined in a package function file. For
`source-case-mismatch`, match the capitalization of the package folders or
function file named in the diagnostic. The inventory scans the checkout's
public `apps/` directory.
Add `--with-runtime` to apply the bundled-runtime target checks for the
current host. The inventory does not assemble or install the runtime. Use
the workflow tests to verify behavior in a delivered package.

Add `--each` to `--check-source` with a selected set of Apps to report
each one's result, including trusted external roots. The command checks
the remaining selections after a failure and exits with status 1 if any
selection failed. Selections by path also include `sourceRoot` in the local
report. The ordinary combined preflight still checks whether the selection
can share one archive.

Scalar `datetime("now", ...)` supports an unzoned clock, `TimeZone="local"`,
and `TimeZone="UTC"`. The default display and `Format="yyyyMMdd_HHmmss"`
flow through both `string` and `jsonencode`. `NaT` constructs shaped missing
datetime values with the same time-zone and format options. The runtime links
same-zone datetime columns, their missingness and indexing, scalar duration
arithmetic, string conversion, and scalar JSON. The optional MAT object profile
preserves the time-zone name, display format, NaT, and submillisecond values in
scalars and columns. For `TimeZone="local"`, the runtime resolves the system
zone through Qt and uses the time-zone database available to Python.

The target links explicit `parfeval(backgroundPool, ...)` calls on one worker.
Use `fetchOutputs` for one or more results. Zero-output workers are supported. Pollable queues carry copied values and preserve
opaque handle identity. Cancellation is cooperative at linked `pause` and
`poll` calls. Workers own their own resources and run cleanup on exit.

The serial target links local serial ports, synchronous unsigned-byte reads and
writes, and buffer clearing. Port enumeration reads the OS inventory without
opening devices. A busy or inaccessible port can still appear in the list and
is checked when connecting. The compiler includes the locked pySerial group
only when the linked App uses serial transport.

The Mark-10 Monitor can be selected explicitly with the MAT object profile for
recording and playback. Build it from the checkout using:

```sh
uv run --project tools/python-packaging --locked python tools/python-packaging/package_labkit_app.py \
  --app labkit_Mark10Monitor_app --mat-objects
```

The packaged workflow has been exercised against a simulated device on macOS
ARM64. For a POSIX smoke test, initialize the unpacked source package with
`launch.sh --check`, then run `coverage/verify_mark10_serial_bundle.py` from the
builder checkout using the package's `.venv/bin/python`. Set `PYTHONPATH` to the
unpacked package directory and pass that same directory as the argument. The
test opens a temporary pseudoterminal. CI runs this smoke for macOS ARM64 and
Linux x64. Physical devices and Windows serial behavior require separate
validation.

NI-DMM Recorder also supports explicit packaging with a locked NI wrapper
group. Connecting requires an x64 Windows host with the NI-DMM driver and
NI System Configuration installed separately. The bundle provides driver
diagnostics on other hosts. Windows CI builds the embedded device package and
checks startup without a driver. Validation with an installed Windows driver
and a physical instrument remains open.

```sh
uv run --project tools/python-packaging --locked python tools/python-packaging/package_labkit_app.py \
  --app labkit_NIDMMRecorder_app --mat-objects
```

The target links only the facade's private device adapters. Measurement
period comes from the vendor C API on the same locked session as the
official NI Python wrapper. The measurement facade and recorder logic are
generated from MATLAB source.

The graphics runtime supports `colormap(ax, rgb)` with an explicit RGB
matrix and `colormap(ax)` on axes with an initialized target palette.
Returned RGB matrices are independent values and can be applied to
another axes.

The orthographic surface preview links `surface(ax, X, Y, Z, C)` with
coordinate vectors or grids, and `view(ax, azimuth, elevation)`. Use one
mesh on linear axes with automatic limits. Scalar CData requires an
explicit RGB colormap. Truecolor CData uses normalized RGB values.
Mixed plot objects, camera interactions, and general three-dimensional
axes styling require additional support.

Line legends return a handle for plain-text labels and linked placements.
Use `AutoUpdate="off"` for fixed membership. The handle supports label
replacement, direction, visibility and box settings. Set `Orientation` and
`NumColumns` to arrange entries, and use `Location="southoutside"` to reserve
room below the plot. Outside corner locations such as `"southwestoutside"`
reserve space to the side and align with the corresponding plot edge. `legend(ax,"show")`
reuses an existing legend, and `legend(ax,"off")` removes it.

`eps` supports double and single precision scalars and arrays, and accepts
`"single"` or `"double"` for spacing at one.

The hidden figure exporter renders PNG and JPEG with an explicit raster
resolution and SVG with vector painting. Use `Padding="figure"` for the
complete canvas and `BackgroundColor` for an opaque export background.
The explicit figure-to-file form of `print` shares the same renderer for
`-dsvg`, `-dpng`, and `-djpeg`. Use automatic paper positioning and an
explicit positive `-rDPI` for raster output.
MATLAB release-version checks require a separate target capability mapping.

For timed UI updates, `timer` links `ExecutionMode="fixedSpacing"` and
`BusyMode="drop"` with a compiled two-argument anonymous callback that
ignores its event argument. Store the timer as a CallbackContext resource
with a cleanup callback that stops and deletes it. Use `postEvent` with
a fixed state/context function to refresh the workbench.

Use `gobjects(n,1)` or `gobjects(1,n)` to preallocate a graphics
vector. Scalar assignments accept staged graphics handles. Size and
logical masks retain the orientation. Empty placeholders are valid
handle objects and are excluded by `isgraphics`.

Use `isprop` to query properties exposed by a target graphics handle.
The query is case-insensitive and returns a logical mask of the same
shape for a handle vector. Use the exact property spelling for property
access. Axes labels expose editable text, and staged lines expose their
coordinates and linked style properties.
In a declared stacked plot, a renderer may extend an axis into subsequent
rows with `ax.Layout.Row = [first last]`. Keep its original first row
and turn off the axes covered by the span. A later render with default
rows restores the standard layout.
Set `ax.Toolbar.Visible` to `"on"` to expose Qt zoom-in, zoom-out and
restore-limit controls. These controls follow linked axis limits.
Axes label calls support `FontSize`, `FontName`, and `FontWeight`;
`title` also supports explicit left, center, or right `HorizontalAlignment`.
For explicit placement on 2-D axes, set `ax.Title.Units="normalized"`
then `ax.Title.Position=[x y 0]`, relative to the plot rectangle.
For the title and primary 2-D axis labels, `Units="pixels"` exposes the Qt
ink bounds via `Extent` and permits moving the painted label via `Position`.
Assign an empty array to clear tick labels while retaining tick positions.
On linear X and Y rulers, set `XTickLabelMode` or `YTickLabelMode` to
`"auto"` to regenerate numeric labels for the rendered state.

`isvarname` follows the portable 63-character MATLAB baseline used by
the target's `namelengthmax`. `intersect` links sorted or stable numeric,
logical, and string vectors with one-based first-occurrence indices.
The linked `containers.Map` operations preserve handle aliases and copy
value-shaped entries on reads and writes. They support `char` and
`int32` keys and `char`, `double`, and `any` values. Use `isKey` to test
membership and `remove` with a key or cell array of keys to delete entries.
`nargin(handle)` reports the declared input count for linked function
handles, with MATLAB's negative count for a trailing `varargin`.
`orderfields` preserves the structure vector orientation and can return its
one-based field permutation. It accepts alphabetical order, a template
structure, an explicit list of names, or a numeric permutation.

Command selection searches the public `apps/` tree and configured private App
roots under `private_apps/apps/`, `LABKIT_PRIVATE_APP_ROOTS`, or repeatable
`--private-root` options. Specify the App checkout or its `apps/` folder for
a private root. Use `--app-root` to select a specific owning folder when a
command is ambiguous. Selection discovers source entrypoints and does not
guarantee that every selected App is supported by the compiler.

From the MATLAB Launcher, check one or more Apps and select **Python** or **Python with Runtime**, then click **Package Checked**. The Launcher writes the existing data-only request, runs the locked CLI asynchronously, and reports the archive or diagnostic in the Launcher log. Install uv before building. The request remains supported for programmatic callers.

From the repository root, run `./launch.sh` on macOS or Linux, or `./launch.ps1` in Windows PowerShell. The shell entry prepares uv and managed Python as needed. Pass `--prepare` to set up the locked compiler environment before packaging. Use `--list` to inspect App availability or `--package APP_COMMAND...` to invoke the same builder. On-demand opening caches the selected App build by its source and tool inputs.

The packager evaluates App-owned source and normalizes supported SDK
constructors. Public source functions in the biosignal, DTA, image, RHS, and
thermal facades can link from MATLAB when their reachable code is supported.
Existing target adapters take precedence. Unsupported constructs and calls
report the location of the source that could not be linked. The image reading
facade uses compiled MATLAB option parsing, path handling, progress callbacks,
and normalization. Qt supplies the image decoder.
The App entrypoint must be a regular MATLAB function file whose primary
function matches its filename and the Definition entrypoint. It is recorded
in the source fingerprints. Python starts from the evaluated Definition
and lifecycle callbacks. Keep portable startup behavior in those callbacks.

An unqualified App-owned helper can live in the caller's `private` folder.
Declaration evaluation and function linking both keep that lookup within
the owning folder. Referenced private helpers are included in the source
fingerprints of the package manifest. Use exact case in package and function
names. Rename case-colliding paths so that an App resolves to the same
sources on case-sensitive and case-insensitive filesystems.

App callbacks and helpers can read a bundled asset using a source-relative
path with literal components, for example
`fullfile(fileparts(mfilename("fullpath")), "assets", "calibration.txt")`.
Keep the file in the `assets` folder next to the calling MATLAB source and
match the spelling and capitalization of each path component.
The linker checks that the file exists inside the owning App and records it
in the bundle's payload fingerprints. Paths that collide under case folding
or contain Windows-reserved components fail during source checking. The
generated path resolves relative
to the installed package, including when launched from another directory.

Repeat `--app-root` to select multiple App roots. The CLI
prints the archive path and defaults to a new system temporary directory.
Use `--output-dir` to retain a selected deliverable. A successful build replaces
an existing archive of the same name. Use `--no-clobber` to keep any existing
archive and make a name collision fail, including when builds publish
concurrently. This option requires an output filesystem that supports hard
links. Multi-App selections use
a short name derived from the sorted App IDs. The Launcher preserves the
original `Definition.AppId`, including case, periods, and hyphens. The builder
encodes identifiers that cannot serve as portable Python or archive names,
including reserved archive metadata names.
Use `--bundle-label` to set an
explicit label of up to 40 uppercase ASCII letters, digits, or hyphens,
starting with a letter or digit. The embedded
launcher, embedded runtime, and dependency manifest use the same target
`uv.lock`. The linker records the runtime capabilities used by each App. The builder
uses those capabilities to select optional modules and lock groups, and
checks or provisions locked distributions before collecting their license material.
Declaration evaluation and linking check that Apps declare the public LabKit
facades they call from layouts, reachable callbacks, and renderers. The App SDK and contract helpers are implicit, and
shared SDK code owns its own dependencies. Preflight reports missing App
requirements as `undeclared-facade` and names the callable and owning function.

Declaration evaluation and callback linking share parsed MATLAB files within
a build. Manifest hashes use the exact bytes that were parsed. Developer
tooling and MATLAB source stay on the build machine.

### MATLAB object archives

Gait Analysis imports Video Marker MAT archives containing MATLAB string
objects. ROI Analyzer uses MATLAB strings and measurement tables in its
project archives. Select the optional object profile for these workflows:

```sh
uv run --project tools/python-packaging --locked python tools/python-packaging/package_labkit_app.py --app-root apps/gait/gait_analysis --mat-objects
```

For a Launcher request, replace the App selection above with
`--request REQUEST_PATH` and keep `--mat-objects` for these workflows. The
linker selects required groups for the requested Apps. If the builder
environment lacks their locked distributions, uv provisions them from the
target project in a temporary environment to collect their license material.

Use `--verified` in place of `--app-root` to build the standard release set
together with Gait Analysis in one MAT object package. Add
`--bundle-label RELEASE` to run the complete catalog against that ZIP with
`coverage/smoke_source_bundle.sh` or `coverage/smoke_runtime_bundle.sh`.
For a complete set built with `--release-version` and named with the
release asset filenames, use
`verify_release.py DIRECTORY TAG SOURCE_COMMIT --mat-objects` to check
provenance and payload hashes against a fresh compile of the release sources.
Run the verifier in the locked base builder environment for either profile.

For ROI Analyzer, use `--app-root apps/image_measurement/roi_analyzer` in
the same command. Its object-enabled package saves and restores the ROI
project archive, including source references, measurement tables, and the
current selection. Add `--with-runtime` to include the macOS ARM64
interpreter and dependencies. The object profile has been tested on macOS ARM64. Its launcher uses
CPython 3.13.18 and prebuilt wheels. Archives built without the profile
continue to use the standard CPython 3.14 runtime configuration.

CI exercises the Gait profile using a source bundle on macOS ARM64 and an
embedded bundle on Ubuntu ARM64 against the synthetic Video
Marker archive in `coverage/references/gait`. To regenerate the reference in
R2025a, use the existing `gaitWorkflowProject` test helper, load its archive
with `gait_analysis.sourceFiles.readPoseFile`, and pass the options from
`oracle.json` to `gait_analysis.analysisRun.computeGait`. The reference records
the pose coordinates and names plus the frame and step tables. The descriptive
MAT-file header has been normalized to remove the host and timestamp.
The standard release catalog uses the default profile. On Ubuntu ARM64,
the pinned `mat-io` release has no wheel. For an embedded MAT object bundle,
build on an Ubuntu ARM64 host with a C toolchain (Ubuntu `build-essential`).
From the checkout root:

```sh
tool="$PWD/tools/python-packaging"
build_dir=$(mktemp -d)
uv venv --python 3.13.18 "$build_dir/env"
uv export --project "$tool" --locked --no-emit-project --group mat-objects > "$build_dir/requirements.txt"
uv pip install --directory "$tool/target" --python "$build_dir/env/bin/python" \
  --require-hashes -r "$build_dir/requirements.txt"
"$build_dir/env/bin/python" "$tool/package_labkit_app.py" --app labkit_GaitAnalysis_app \
  --mat-objects --with-runtime --output-dir "$build_dir"
```

The embedded build checks the locked source hash and allows only `mat-io`
to build from source. The builder, embedded packager, and source launcher
read build constraints from the target project's `pyproject.toml`. The deployed embedded bundle runs with the normal Ubuntu Qt system
libraries. For an Ubuntu ARM64 source bundle, the first launch requires
the Qt system libraries and a C toolchain. The launcher permits a source
build for the locked `mat-io` dependency and uses wheels for the remaining
dependencies.

### Video Marker source bundle

Video Marker uses the uv-managed source form. The pinned PyAV wheel
includes FFmpeg libraries. The source archive records the dependency
and uv fetches the wheel on the destination. The embedded target rejects
this dependency because it would redistribute those codec binaries.
[PyAV wheel documentation](https://github.com/PyAV-Org/PyAV/blob/v19.0.2/docs/overview/installation.rst)

On macOS ARM64, build the Video Marker source ZIP with the MAT object profile:

```sh
uv run --project tools/python-packaging --locked python tools/python-packaging/package_labkit_app.py \
  --app labkit_VideoMarker_app --mat-objects
```

On Ubuntu ARM64, install the Qt libraries and a C toolchain on the build
and destination machines. Use the same build command and run
`sh launch.sh` from the extracted bundle. uv initializes the locked
environment and builds the pinned `mat-io` release for ARM64.

The source ZIP includes the linked video adapter and lock. uv fetches the
codec wheel when configuring the package. Embedded video packages are
unavailable while bundled codec redistribution is being evaluated. The
MATLAB product permits H.264 export on macOS and Windows. Other targets
preserve its explicit refusal. Indexed reads currently decode from the
start on a cache miss.

### Bundles with an embedded runtime

Add `--with-runtime` to the source build command on macOS ARM64, Ubuntu
24.04 ARM64, Ubuntu 26.04 x86-64, or Windows x64. It assembles an archive
for the build host's platform with
uv-managed CPython 3.14.4 and locked binary wheels. Building can download
the interpreter and dependencies. On macOS, the packager preserves the interpreter's relative library ID. If uv rewrites that ID during installation, the packager uses Apple's Command Line Tools to restore it. On Ubuntu, the
runtime uses the host GNU C library and the Qt system libraries listed
below.

Extract with a tool that preserves executable permissions, such as macOS
Archive Utility, `ditto -x -k`, or Linux `unzip`. Run `launch.sh` on macOS
and Linux, or `launch.ps1` in Windows PowerShell. From the repository root run
`bash tools/python-packaging/coverage/smoke_runtime_bundle.sh ARCHIVE`
to check an extracted and moved bundle from another working directory
with an empty HOME and no uv on PATH. Four-App archives run the same
focused checks in both formats. The Linux ARM64 runtime was verified in
a no-MATLAB Ubuntu guest with no external network interfaces. The optional
release workflow prepares runtime archives for macOS ARM64, Linux ARM64,
Linux x86-64, and Windows x64 when enabled.

### Python-only CI smoke

The public archive probe opens every compiled public App offscreen against a dark
desktop palette and checks the native light background, workbench tools,
divider resize limits, and declared page navigation at two window sizes. The
per-App bundle probes exercise callback outcomes and exports using synthetic
inputs or saved native references. External App probes package independent
MATLAB definitions and exercise their controls and callbacks.

Run `bash tools/python-packaging/coverage/smoke_source_bundle.sh` from the
repository root. App changes trigger source preflight for the entire public
App tree. Any unsupported public App fails source preflight. The workflow catalog in `coverage/workflow_apps.tsv` selects
Apps for source smoke and release archives. Each
release archive includes the standard-profile Apps and runs their workflow
checks against that archive before publishing. The release builder checks for
a clean checkout and the same source commit before exposing the archives.
Before publication, the archive verifier checks that each locked dependency
has metadata with its expected package name and version.
The launchers report the release version and source commit with `--version`.
Local builds report the LabKit base commit and indicate when the checkout had
uncommitted changes. The manifest also records hashes of the App and SDK
source inputs. A versioned release build requires a clean LabKit checkout.
The graphical selector lists the bundled App display names and App versions from MATLAB
Definitions. Command-line selection continues to use App IDs.

The standard profile includes FLIR Thermal. Its smoke test imports an
anonymous RJPEG from `testfixtures.thermal.writeRjpeg` with the default
two-by-three raw matrix, compares it with the native temperature reference,
selects Iron, and checks temperature CSV and image exports.

The MATLAB-object source profile also includes Video Marker. Its linked video
dependencies are installed by uv when users initialize the source ZIP. The
MATLAB-object embedded profile selects its Apps separately and omits Video
Marker under the current FFmpeg redistribution boundary.

Both MATLAB-object profiles include Figure Studio. Its smoke test imports
a native FIG made with `imagesc([0 .5; .5 1])` and explicit synthetic RGB rows
`[.125 .25 .5; .375 .5 .625; .75 .875 1]`. It checks the RGB values and the
editable FIG after reimport. The reference files omit the original file
creation time.

The combined test fixture covers Chrono Overlay, CIC, CSC, DIC Postprocess
and VT Resistance. EMG Review, EIS, RHS Preview,
Curvature Measurement, DIC Preprocess, ROI Analyzer, Response Review Stats,
T-Test Wizard, Image Match, Image Enhance, Batch Crop and Nerve Response Analysis run from standalone archives. The source and embedded
checks share the standalone verifiers. Curvature exercises image import,
trace gestures, circle fitting, CSV and 300 DPI overlay PNG. DIC Preprocess
exercises paired anchors, registration, crop, mask and image export. ROI Analyzer covers
point editing, measurement, CSV and parameter JSON. The optional MAT object
profile also verifies project archive save and reopen. Response Review Stats
checks range edits, aligned previews, and metric CSV export. T-Test Wizard
checks table import, group capture, table edits, Welch statistics, a plot
mode change, and both CSV exports in the source and relocated macOS ARM64
embedded archives. Image Match checks six matching modes, undo, previews,
PNG and JPEG export, manifests, changed references and history reset. RHS Preview
exercises waveforms, range gestures, channel-role editing, and protocol and
filter JSON exports. Nerve Response Analysis exercises two synthetic RHS
recordings, event detection, paired response metrics, missing-channel
diagnostics, JSON export and reset. With `LABKIT_TEST_MAT_OBJECTS=1`, CI
also exercises Video Marker from its source archive, including frame
marking, CSV export and MAT session restore. On macOS the check also
exercises MP4 export. Video Marker is currently a source-only catalog entry.

The shared CI matrix runs on macOS ARM64, Ubuntu ARM64 and x86-64, and
Windows x64. CI Gate requires this matrix for main pushes, full PR validation,
and PR changes affecting cataloged Apps or their tests. Each platform
validates a source package and a relocated standard embedded release package.
The embedded checks use the bundled interpreter with uv absent from PATH.

For a task-branch rehearsal, run the Development Feedback workflow with
`python_packaging=true`. This runs the same matrix on the selected branch
without the MATLAB feedback job or a release operation:

```sh
gh workflow run development-feedback.yml --ref BRANCH -f python_packaging=true
```

At source commit `0e159668218a5b6a49ad42cd4a47d23e8dbfcf97`, an Ubuntu
24.04.5 ARM64 guest with no MATLAB, Octave, or host directory mounts passed
the eight-App source smoke from a fresh uv cache. The run used uv 0.13.10
and CPython 3.14.10. The guest had the Linux Qt system libraries installed
by the CI job above.

The five-App embedded archive used CPython 3.14.4 and passed its package
checks again after relocation, with only a loopback network interface and
the build checkout hidden from the launch namespace. The source archive
and the macOS ARM64 and Linux ARM64 embedded archives passed the release
fingerprint and provenance comparison locally. To reproduce the local
release check, use the same tag argument on both builders and put their
outputs in a single directory:

```sh
bash .github/scripts/build_python_release_assets.sh v0.0.0 OUTPUT_DIRECTORY
uv run --project tools/python-packaging --locked python -B \
  tools/python-packaging/verify_release.py OUTPUT_DIRECTORY v0.0.0 "$(git rev-parse HEAD)"
```

The build script creates local candidate archives and runs the package
smoke checks. The comparison command requires the source ZIP and all four platform ZIPs.

### Chrono Overlay standalone verification

In MATLAB R2025a, add `tools/python-packaging/coverage` to the path and
call `chronoOverlayReference(root, outputDirectory)` with an existing
ignored output directory. The reference uses public test fixtures and
the original App renderer and CSV writer. It generates three cases
including a pair of traces on different aligned time grids.

Build and extract the Chrono Overlay archive using the generic command
above. Copy `coverage/verify_chrono_bundle.py` into the extracted bundle
and, from there, run:

```sh
QT_QPA_PLATFORM=offscreen uv run --locked python verify_chrono_bundle.py REFERENCE_DIRECTORY
```

The comparison covers both axes, line colors and coordinates, legends,
display settings, viewports, and numeric CSV values. The same probe
checks selection, deduplication, removal, clearing, rejected inputs,
canceled exports, export failure recovery, and close followed by a fresh
window. Workflow evidence is scoped to the locked macOS ARM64 environment.
Persistent-session reopen and native dialogs are outside this verification.
## Character vector regression

The shared compiler supports scalar case conversion and 1-based character
vector reads, replacement, deletion and single-character append. R2025a
reference cases cover ASCII and accented Latin text. To reproduce, add
`coverage` to the MATLAB path and write the reference with the following code,
using an absolute path in the ignored artifacts directory.

```matlab
writelines(jsonencode({charCaseProbe('alpha'), charCaseProbe(char([233 99 104 111]))}), output)
```

From this tool directory, run
`PYTHONPATH=. uv run --locked python coverage/verify_char_case.py REFERENCE_JSON`.

## Scientific equivalence

From the repository root with the Iontophoresis Design App and this tool's
`coverage` directory on the MATLAB path, generate synthetic reference files
in an existing ignored output directory.

```matlab
for mode = ["bulk","parallel","limited","layer","default"]
    result = designSolveProbe(mode);
    save(fullfile(output, "solve-" + mode + ".mat"), "result", "-v7")
end
```

From this tool directory run
`PYTHONPATH=. uv run --locked python coverage/verify_design_solve.py OUTPUT_DIRECTORY`.
The check links the same input generator and solver, compares field arrays,
transport histories and terminal quantities, and reports maximum errors.
The standalone archive test separately drives the workbench through Qt.

## Anonymous functions and private helpers

The compiler links expression-bodied anonymous functions with
capture-by-value and the observed two-dimensional, one-output `arrayfun`
forms. It also resolves unqualified helper calls in the source owner's
MATLAB `private` directory, including calls between its private helpers.

With `coverage` on the MATLAB R2025a path, generate the test reference with
`writelines(jsonencode(arrayFunProbe()), output)`. Then run
`PYTHONPATH=. uv run --locked python coverage/verify_array_fun.py REFERENCE_JSON`.
Evidence covers numeric, logical and cell results, column-major ordering,
an empty array, and structure record evaluation. Nested anonymous
functions, multiple arrayfun outputs, and general function handles remain
outside this check.

## Structure field removal and cell assignment

The shared runtime links `rmfield` on scalar and vector structures,
including empty vectors with a field schema. It also supports numeric
`num2cell` and replacing a two-dimensional cell slice through parenthesis
indexing. The regression covers a column assignment with a logical
cell, ordered field removal, unchanged input, and the missing-field error.

With `coverage` on the MATLAB R2025a path, generate the reference using
`writelines(jsonencode(removeFieldsProbe()), output)`, then run
`PYTHONPATH=. uv run --locked python coverage/verify_remove_fields.py REFERENCE_JSON`.

## Path parts and record keys

The shared compiler supports one, two or three `fileparts` outputs for
scalar character and string paths, horizontal concatenation of structure
field lists, and one-output `unique` for sorted or stable vectors. The
macOS R2025a comparison covers ten path forms, repeated numeric record
keys, distinct NaN entries, and column orientation.

Scalar `fullfile` joins components with platform separators and collapses repeated internal separators and intermediate dot segments. It preserves parent-directory segments and does not resolve the path against the filesystem. A rooted component after the first is joined to the preceding path. The packaged ROI Analyzer check restores projects with both relative and absolute image references. The local native path oracle used MATLAB R2025a on macOS. Native MATLAB Windows drive and UNC edge cases remain unverified.

The reference is a JSON object with `paths` containing the output of
`pathPartsProbe` for each input in `coverage/verify_path_parts.py`, and
`unique` containing the output of `uniqueFieldsProbe()`.
Run `PYTHONPATH=. uv run --locked python coverage/verify_path_parts.py REFERENCE_JSON`.

## DTA curve extraction

The shared DTA facade links the four outputs of `labkit.dta.getCurveXY`.
The MATLAB R2025a comparison exercises first-match duplicate headers,
case-sensitive lookup, paired NaN removal, retained infinity, and column
shape. Generate the reference with `coverage` on the MATLAB path using
`writelines(jsonencode(curveXYProbe()), output)`. Then run
`PYTHONPATH=. uv run --locked python coverage/verify_curve_xy.py REFERENCE_JSON`.

## Tagged plot lines

Generated plots preserve per-line widths and tags. The shared graphics
adapter supports `findobj` by line type or tag, and deletes matching handles
without removing unrelated curves. Lookup order and handle validity are
checked against native MATLAB, including a no-match deletion and mixed
widths on a single axis.

The graphics adapter also supports literal `get(groot, ...)` queries for
`ScreenPixelsPerInch` and `DefaultFigureVisible`. The Python target uses the
active Qt primary screen's logical DPI and defaults to hidden figures on
the offscreen and minimal Qt platforms.

`disableDefaultInteractivity` turns off the target's built-in plot zoom
and data tips for that axes. Declared App interactions remain available.
The toolbar adapter supports the hidden state requested by renderers.
Staged axes accept the zero-argument `panInteraction`, `zoomInteraction`
and `dataTipInteraction` constructors in `Interactions`. The Qt plot
implements drag panning, wheel zoom and point tooltips, including independent
ranges for dual Y rulers. Line and axes clipping use the plot rectangle.

With `coverage` on the MATLAB R2025a path, run `taggedLinesProbe(ax)`
on a fresh hidden axes. Write the result as JSON field `out`, and include
the remaining line's `Tag` and `LineWidth` as `tag` and `width`.
Verify with `PYTHONPATH=. uv run --locked python coverage/verify_tagged_lines.py REFERENCE_JSON`.

## CSC build and startup

The compiler supports logical type predicates, scalar text comparison
against string or character-cell arrays, shape-preserving `cellstr`, and
column iteration over numeric, logical, and text arrays. Generate the
MATLAB R2025a reference by adding `coverage` to the path and running
`writelines(jsonencode(cycleChoiceProbe()), output)`. Verify with
`PYTHONPATH=. uv run --locked python coverage/verify_cycle_choice.py REFERENCE_JSON`.

The relocated runtime check opens and closes a hidden App window using the
bundle Launcher's startup code. The CSC workflow also checks synthetic CV/CT
import, plotting, result rows and CSV exports against MATLAB.

## Python-only declaration evaluation

From this tool directory, run
`uv run --locked python declaration_source.py APP_SOURCE_ROOT`. This reads
the original MATLAB declaration and layout helpers through the same parser
and package symbol resolver as the compiler. It emits the explicit SDK
constructor graph with source-relative callback references. This diagnostic output is the intermediate constructor graph. The
packaging command applies the supported SDK defaults and normalizes the graph.

To generate a comparison reference from R2025a, run the following from the
repository root with `commit` set to the checkout's Git SHA.

```matlab
source = fullfile(pwd, "apps", "electrochem", "chrono_overlay");
addpath(source, fullfile(pwd, "tools", "python-packaging"));
output = string(tempname) + ".json";
extract_plan(chrono_overlay.definition(), source, output, commit);
```

The focused comparison uses the previously exported MATLAB PlatformPlan as
an oracle. To repeat it, run
`PYTHONPATH=. uv run --locked python coverage/verify_declaration_source.py APP_SOURCE_ROOT MATLAB_REFERENCE_JSON`
against Chrono Overlay. Add `--plan-only` to compare the complete CSC, CIC,
or VT Resistance plan against its own MATLAB reference.
The Chrono check also independently verifies metadata,
selected explicit layout options, and callback references. It
also re-evaluates a temporary App copy after a source edit. No MATLAB
process is used during this check.

## Independent Force Impulse workflows

Run `python coverage/verify_independent_app.py` with the locked builder
interpreter to build and test the fixture as an external App. Supplying a
temporary App root as the first argument writes the baseline MATLAB sources
there for native comparison. From LabKit's root, run the following with
`LABKIT_GUI_TEST_MODE=hidden` and replace `APP_ROOT` with that folder:

```matlab
set(groot, "DefaultFigureVisible", "off");
addpath(fullfile(pwd, "tools", "python-packaging", "coverage"));
verifyIndependentAppNative("APP_ROOT", 3, [0 0.5 1]);
```

Pass `--revised` after a second source destination to write the evolved
fixture. It adds a private helper called by the integration callback, a
peak-force result column, and a new default gain. Its edited asset and
time-scale formula yield 12 N s and a 12 N peak after setting the gain to
three. Check it in the same native session:

```matlab
verifyIndependentAppNative("REVISED_APP_ROOT", 12, [0 1 2], ...
    InitialGain=2, PeakN=12, CheckPeakColumn=true);
```

The fixture imports a synthetic force trace using `labkit.biosignal.readRecording`.
To reproduce the source update, double `sourceTimeSeconds` in
`+force_impulse/+analysisRun/measure.m`. Repeat the native probe with
expected impulse `6` and time vector `[0 1 2]`. The Python verifier also
relocates the App, changes its product ID and display name, and updates the
force in the bundled CSV.

## CV/CT loader reference

The linked `labkit.dta.loadFile` returns CV/CT items as well as chrono
items. The differential covers scan rate in V/s, all curve headers, units,
numeric data and masks, parser logs, and status. MATLAB R2025a generates
the fixtures with `cvctLoadReference(root, outputDirectory)` after adding
`coverage` to the path. Then run
`PYTHONPATH=. uv run --locked python coverage/verify_cvct_load.py REFERENCE_DIRECTORY`.
Seven reference cases exercise automatic and explicit selection, missing
scan rate, kind mismatch, invalid content, and missing file.

The shared runtime now handles `find` on real numeric and logical arrays,
including column-major indices and explicit row, column, and empty shapes.
Run `PYTHONPATH=. uv run --locked python coverage/verify_find.py` from this
directory to check the R2025a cases and iteration after transpose.

Run `PYTHONPATH=. uv run --locked python coverage/verify_matrix_pages.py` for the following linked cases. The source archive smoke suite runs this probe as well.

| Operation | Verified boundary | Comparison |
| --- | --- | --- |
| `rot90`, `permute`, `circshift`, `mat2cell`, `sub2ind`, `ind2sub` | Integer quarter turns in dimensions 1 and 2, unsplit image pages, one-based column-major subscripts including large two- and three-dimensional index conversions | Exact shape, class and pixel order. Invalid subscripts must fail. |
| Horizontal concatenation | Nonempty real and complex double matrices of equal height | Preserves imaginary coordinates. Mixed precision with complex columns is rejected. |
| `^` | Nonnegative integer powers of complex scalars, and the half power of a finite real symmetric single or double matrix with nonnegative eigenvalues | Check a full quarter turn cycle, precision and reconstruction. Reject negative or fractional powers of complex bases and unsupported matrix powers. |
| `size`, `true`, `false` | Separate dimension indices or a vector for size queries, scalar extents or a row of extents for dense logical allocation up to 32 dimensions | Explicit indices preserve order and repetitions. A shorter output list folds trailing dimensions only when the query omits dimension indices. |
| `cat`, `repelem`, `repmat` | Compatible dense pages with matching numeric classes, two-argument vector repetition and numeric tile repetition | Check page order, complex components, empty shapes and rejection of inconsistent dimensions. |
| Numeric assignment | For a scalar, `A(end+1)` extends the row and `A(end+1,1)` extends the column. Two subscripts can grow a matrix at one position or across a complete row or column. | Check zero-filled gaps and conversion to the destination class, including integer saturation. |
| Logical arithmetic | Two dense logical operands under addition, subtraction or multiplication | Check double counts, signs and singleton expansion in MATLAB dimension order. |
| `diag`, `movmedian` | Signed offsets on dense and sparse diagonals, and real moving medians along one dimension | Check extraction, construction, partial windows, integer midpoint rounding and logical input. |
| Left division | Finite dense double systems, including complex coefficients, with a nonsingular square or full-column-rank tall divisor | Compare the solution and residual. Reject underdetermined and rank-deficient systems. |
| Linear indexed assignment | Numeric vector with matrix-shaped indices and replacement | Traverse both in column-major order and preserve the target vector orientation. |
| Elementwise `min`, `max` | Real single array with a double scalar in either order | Keep the single array precision when clipping values. |
| Cell rows | Expanded cell lists with empty numeric slots and populated cell rows | Check the resulting cell type, element order and row width. |
| Indexed page assignment inside a cell | Existing numeric tensor in an indexed cell, three subscripts | Write the updated tensor back to the selected cell. Other cells keep their original values. |
| `tan` | Single and double angles in radians, real or complex | Preserve shape and precision, including empty arrays. Check known angles within four machine epsilons and reject integer arrays. |
| Matrix multiplication | Two real single matrices with conforming inner sizes | Exact class and values on small integers. Incompatible sizes raise a numerical error. |
| Matrix right division | Two real single matrices with matching column counts and a nonsingular square divisor | Exact class and binary fractions. Singular divisors and pages are rejected. |
| `pagemtimes`, `pageinv`, `chol`, `eig` | Conformable pages, nonsingular inverses, positive definite Cholesky and Hermitian eigensystems | Check reconstruction and eigenvalues. Eigenvector signs can vary. |
| `contourc`, `imread` | Binary planes at level 0.5 and 8-bit RGBA PNG | Exact contour coordinates and separate alpha for three outputs. One output includes compositing. |
| `RandStream`, `randperm`, `randi` | Explicit MT19937 seeds, full and partial permutations | Check selected indices and subsequent draws against MATLAB. |
| `conncomp`, `dmperm` | Undirected graphs and symmetric sparsity patterns with full diagonal | Check block membership including isolated nodes. A valid permutation need not be unique. |

For finite real scalar bounds, `a:d:b` and `a:b` return a double row by default, even for whole numbers. An explicit single or supported integer operand selects the row class. Non-double numeric operands must agree on the class. Integer rows require whole-number operands and bounds within the class range. A zero step or a step pointing away from the endpoint returns an empty row of that class.

`find` and `ind2sub` return double indices. The third output of `find` retains the input value class. A stored one-by-one array keeps both dimensions when read with a row of indices. A numeric or logical scalar also has a first page. Page reads can repeat that page, and assignment can grow the page axis using the same class and shape rules as a larger array.

The compiler links single-output `min` and `max` for numeric reductions and comparisons. With two outputs, the default reduction uses the first nonsingleton dimension and returns one-based indices for the first occurrence. The linked explicit-dimension form accepts one positive dimension, including a page or a trailing singleton. A tie returns the first matching position. An all-NaN slice returns NaN and index one. Run `PYTHONPATH=. uv run --locked python coverage/verify_reductions.py` to check matrix, vector, empty, NaN and tie cases against Base MATLAB output.

`cumsum` and `cumprod` work along the first nonsingleton dimension or one positive integer dimension. They preserve shape, single or double precision and complex values. Logical inputs produce doubles. Integer arrays keep their class and saturate at each step. A dimension beyond the rank has length one. Reverse accumulation and missing-value flags are outside this subset.

Default `sum` and `mean` use the first nonsingleton dimension. The `omitnan` option applies the same reduction dimension and retains MATLAB's empty and all-NaN results. Default reductions accumulate logical and integer inputs as double and preserve single-precision floating-point inputs. Both operations also accept a positive dimension, a vector of unique positive dimensions, or `"all"`. Dimensions beyond the array rank are singleton dimensions.

The graphics adapter now accepts real scalar and logical inputs to `grid`
and `hold`, as well as on/off text. The source-only
CSC archive imports the synthetic `cvct normal.DTA` fixture,
populates four result rows and two plots, and writes both results and CV data
CSVs. The shared runtime links row/column cell slice assignment and scalar
numeric repetition. Generate `csc-reference-results.csv` and
`csc-reference-cv.csv` with MATLAB R2025a by loading the synthetic fixture via
`labkit.dta.loadFile(path, "cvct")`, then calling
`csc.resultFiles.writeResultsCSV` and `csc.resultFiles.writeVoltageCurrentCSV`.
Use `mode`, `area_cm2`, and `ignoreEdgeCycles` from `csc.initialData()`
(the project parameter for `area_cm2` is `area`).
From the extracted bundle directory run
`PYTHONPATH=. QT_QPA_PLATFORM=offscreen uv run --locked python /path/to/coverage/verify_csc_import.py /path/to/fixture.DTA /path/to/references`.
The verifier compares both exports field by field for that synthetic case.
Plot data differential, nondefault settings, and multi-file variants remain open.
The runtime shares struct vector indexing with scalar structs. Run
`PYTHONPATH=. uv run --locked python coverage/verify_struct_index.py` to
check scalar and logical selection, retained empty fields, and bounds.
Run `PYTHONPATH=. uv run --locked python coverage/verify_cell_index.py`
to check cell parenthesis selection and MATLAB result orientation.
The source-only declaration evaluator resolves scalar struct fields and string
concatenation. The plan normalizer handles read-only data tables and typed
file selection callbacks. CSC's complete normalized plan matched its MATLAB
R2025a reference exactly. The independently built source-only ZIP passed the
same synthetic import and dual-export differential.

CIC and VT Resistance reuse source evaluation of optional positional
arguments and SDK control value-change callbacks. Their complete plans match
the MATLAB R2025a reference. The shared graphics runtime translates finite
scalar `xline` and `yline` guides with the supported styles and labels.
Reference lines use the native default opacity. The `Alpha` name-value
argument and handle property control the stroke opacity independently of
the label. Dashed, dotted and dash-dot strokes use the same pitch rules in
data traces, guides and legend symbols.
Run `PYTHONPATH=. QT_QPA_PLATFORM=offscreen uv run --locked python coverage/verify_graphics_guides.py`
from the tool directory using an environment with Qt installed. Source-only
packaging for CIC and VT Resistance now links the CSV writers, including
write-mode streams, scalar formatted output, and unused function-local
`onCleanup` guards. The focused test compares real linked writers with
MATLAB R2025a CSVs generated by calling each writer with a scalar
`struct('name','fixture')`. Name the references `cic-matlab.csv` and
`vt_resistance-matlab.csv`. From this directory run
`PYTHONPATH=. uv run --locked python coverage/verify_export_streams.py ../.. REFERENCE_DIRECTORY`.
The same probe covers scalar `fprintf` with a leading format string or stream 1 or 2. Console counts use UTF-16 code units. File counts use bytes in the encoded output.
The shared DTA adapter links `getColumn`. Run
`PYTHONPATH=. uv run --locked python coverage/verify_dta_column.py` for
case-insensitive first-match selection, empty shapes and malformed data.
The shared DTA adapter also links `detectPulses` with the same mode
normalization as the DTA loader. Run
`PYTHONPATH=. uv run --locked python coverage/verify_dta_pulses.py REFERENCE_JSON`
against the R2025a synthetic pulse reference. The comparison includes
metadata modes, measured-current fallback, unavailable steps and NaNs.
The shared plot adapter supports the marker-only, dashed and black solid
line forms used by the resistance and charge annotations. Run
`PYTHONPATH=. QT_QPA_PLATFORM=offscreen uv run --locked python coverage/verify_plot_markers.py`
from the tool directory. Linked `xlim` and `ylim` queries read staged
axis bounds. Explicit and tight bounds are checked against MATLAB.
Automatic bounds follow the target Qt viewport padding.
Run `PYTHONPATH=. uv run --locked python coverage/verify_axis_limits.py`
to verify the getter. The DTA column verifier also checks `getMainCurve`
selection priority. The shared renderer supports edge-free RGB polygons with alpha
and staged patch stacking. Run
`PYTHONPATH=. QT_QPA_PLATFORM=offscreen uv run --locked python coverage/verify_graphics_patches.py`
to verify the offscreen result. Both apps also pass a packaged synthetic
DTA workflow with the initial project parameters, including result tables,
data-coordinate annotations, and byte-identical native CSVs. Generate
`cic-workflow-native.csv` and `vt_resistance-workflow-native.csv` with the
respective `sourceFiles.loadProjectItems` and `resultFiles.writeResultsCSV`
functions, using `initialData().parameters` and MATLAB string paths.
Pass the CIC project `cicUnit` to its CSV writer. From the extracted
two-App bundle run
`PYTHONPATH=. QT_QPA_PLATFORM=offscreen uv run --locked python /path/to/coverage/verify_pulse_bundle.py /path/to/synthetic-pulse.DTA /path/to/references`.
The hidden Qt verifier checks both default and edited parameters.

A source-only archive assembled with both `--app-root apps/electrochem/csc`
and `--app-root apps/electrochem/chrono_overlay` lists both Apps through
`launch.sh --list`. Both existing bundle verifiers passed in the same
extracted environment on macOS ARM64.

The pulse workflow verifier also edits CIC area and delay, and VT Resistance
window and pulse mode, through Qt controls. Generate
`cic-edited-native.csv` with `areaOverride="2"` and `delayUs=20`, and
`vt_resistance-edited-native.csv` with `steadyWindow="Center 60% median"`
and `pulseMode="Auto from Im only"`, using the same native reference
procedure.

The archive manifest lists App-relative SHA-256 fingerprints for source
files read by declaration evaluation and linking, the normalized input
plan fingerprint and its origin, and fingerprints of the assembled Python
payload and target dependency lock. A supplied reference plan records that
plan and the linked source inputs. Its prior extraction may have read
additional MATLAB source. The framework checkout commit remains recorded
separately from App file contents.

EIS declaration evaluation now handles its Unicode impedance unit catalog,
the default choice derived from an empty named struct, and local anonymous
layout helpers. Compare those values with
`PYTHONPATH=. uv run --locked python coverage/verify_declaration_values.py EIS_SOURCE_ROOT REFERENCE_JSON`.
The packaged `coverage/verify_eis_bundle.py` workflow checks DTA import, the four plots, grouping, and raw and grouped CSV exports.

Declaration evaluation supports scalar indexing and concatenation of cell
rows, dynamic scalar struct fields, string row operations, and the
`eps` and `realmax` constants. Compare the DIC Postprocess PlatformPlan with `verify_declaration_source.py --plan-only`. The packaged `coverage/verify_dic_bundle.py` workflow checks input controls, default and edited overlays, summary results, and exports.

The shared callback logger accepts a caught MATLAB exception through
`Exception=...`. The target retains its diagnostic identifier and safe
message, and omits stack data. MATLAB R2025a and the compiled fixture in
`coverage/verify_exception_log.py` agree on safe, path-bearing, and oversized
messages. The compiler also links `join` for nonmissing string arrays
with scalar delimiters and `newline` as a char scalar.
The linker supports single-output `regexp` start offsets and token captures
with optional `once` for scalar text in the tested regex subset. It also
supports scalar brace reads from string arrays, which return char rows.
`coverage/verify_regex.py` exercises those rules and the original App tag helper.

The runtime accepts real three-dimensional arrays at compiled call boundaries
and links elementwise extrema on them. It also links `isfloat` for represented
types and `imwrite` for nonempty real floating-point or uint8 grayscale/RGB
PNG images. Native integer storage still represents MATLAB double literals in
generated code. `coverage/verify_png_export.py` checks decoded pixels through
the unchanged DIC export helper.
Hidden figures support PNG export and `copygraphics` with
`ContentType="image"` and an explicit positive integer `Resolution`.
Use `axes(Parent=fig,Units="pixels",Position=[x y width height])` for each
panel in a multi-panel figure. The shared raster renderer places the
panels on the figure canvas using their bottom-left pixel coordinates.

`copyobj` can copy an axes into an empty staged figure or copy supported
plot children into an existing axes. A child copy into an empty axes can
include one opaque image below the other children. The copies retain paint
order and independent data. The adapter leaves callbacks and App data
with the original handles.

### FIG input

R2025a saves the tested figures as MCOS objects in `hgM_080000`. The locked
`mat-io` backend recovers selected data and style fields without
instantiating native graphics. The Python adapter links
`openfig(path,'invisible')` into the shared staged figure model. It handles
one numeric axes with line graphics, a single flat orthographic mesh,
or a single opaque image. Indexed images retain their raw CData,
coordinate endpoints, mapping and stored RGB palette. Scaled images
also retain recorded color limits and the native [0, 1] default when MATLAB
omits that value. An editable FIG export can reconstruct one bottom raster on
held axes and retain its coordinates, mapping and existing axes limits.
Mixed graphics, custom surface
styling and indexed images without a stored palette require additional
target support.
Figure Studio still has additional source and graphics requirements.

Generate the synthetic references in Base MATLAB with hidden figures:

```matlab
folder = tempname;
mkdir(folder);
f = figure("Visible", "off");
a = axes(f);
h = plot(a, [1 2 4], [2 3 7], "r--", LineWidth=2, DisplayName="Synthetic series");
title(a, "Synthetic plot");
xlim(a, [0 5]); ylim(a, [0 8]);
savefig(f, fullfile(folder, "line.fig"));
r.line = struct("x",h.XData,"y",h.YData,"color",h.Color,"width",h.LineWidth, ...
    "style",h.LineStyle,"label",h.DisplayName,"title",a.Title.String,"xlim",a.XLim,"ylim",a.YLim);
close(f);
f = figure("Visible", "off");
a = axes(f);
h = image(a, uint8([0 12;20 50]));
savefig(f, fullfile(folder, "raster.fig"));
r.raster = struct("pixels",h.CData,"type",class(h.CData),"ydir",a.YDir);
close(f);
f = figure("Visible", "off");
a = axes(f);
surface(a, [0 2 4], [0 3], [0 1 0; 2 3 2], [0 1 2; 1 2 3]);
colormap(a, [1 0 0; 0 0 1; 0 1 0]);
clim(a, [-1 1]);
view(a, 25, 40);
zlabel(a, "Height");
savefig(f, fullfile(folder, "surface.fig"));
close(f);
map = [1 0 0; 0 0 1; 0 1 0];
f = figure("Visible", "off");
a = axes(f);
image(a, [2 4], [5 7], uint8([0 1; 2 9]));
colormap(a, map);
savefig(f, fullfile(folder, "indexed.fig"));
close(f);
f = figure("Visible", "off");
a = axes(f);
imagesc(a, [2 4], [5 7], [-2 -0.5; 0.25 2]);
clim(a, [-1 1]);
colormap(a, map);
savefig(f, fullfile(folder, "scaled.fig"));
close(f);
f = figure("Visible", "off");
a = axes(f);
imagesc(a, [2 4], [5 7], [0.5 1.5; 2 3]);
clim(a, [0 1]);
colormap(a, map);
savefig(f, fullfile(folder, "default-scaled.fig"));
close(f);
writelines(jsonencode(r), fullfile(folder, "figure-reference.json"));
disp(folder);
```

From `tools/python-packaging`, run
`PYTHONPATH=. uv run --locked --python 3.13.18 --no-build --group mat-objects python coverage/probe_fig_input.py FOLDER`.

After the Python probe, reopen `editable surface.fig` in hidden MATLAB
to check the native surface object and axes metadata:

```matlab
f = openfig(fullfile(folder, "editable surface.fig"), "invisible");
a = findobj(f, Type="axes");
h = findobj(a, Type="surface");
assert(isequal(h.ZData, [0 1 0; 2 3 2]));
assert(isequal(h.CData, [0 1 2; 1 2 3]));
[az, el] = view(a);
assert(az == 25 && el == 40);
assert(isequal(clim(a), [-1 1]));
assert(isequal(colormap(a), [1 0 0; 0 0 1; 0 1 0]));
close(f);
```

The Python `savefig` adapter writes an editable legacy FIG for hidden
figures with line panels, one raster below line overlays, or a single
mesh per surface axes. It preserves source samples and relevant axes
properties, including stored color maps and limits. Use Base MATLAB or
Python `openfig` to reopen the legacy file. Writing uses the `mat` group.
The MAT reader does not expose concrete plot types for the tested
mixed MATLAB MCOS figures. Legends, colorbars, and dual Y rulers require
additional target support.

The shared Qt renderer supports `yyaxis(ax, "left")` and
`yyaxis(ax, "right")` for ordinary line plots, with independent Y bounds,
scales, and labels on the two sides. It also fills single-series
`area(ax, x, y)` plots on linear axes, with an optional numeric baseline
and explicit fill and edge styles. Circular `scatter(ax, x, y)` supports
a common size and color, optional filled markers, and a returned graphics
handle. Numeric-group `boxchart` returns a chart handle with its original
coordinates and display name. Editable MATLAB FIG export covers line objects.

The shared renderer links one truecolor RGB image per axis with default
pixel-centered coordinates, reversed Y, and equal data units through
`axis image`. `coverage/verify_image_renderer.py` exercises the original
DIC renderer with populated and empty axes and offscreen Qt painting.

The compiler links single-result `fminsearch` for a finite real initial
array and a one-argument anonymous objective returning a finite real scalar.
The target uses locked SciPy Nelder–Mead and preserves the shape of the
initial array. Linked `optimset` settings cover silent display, evaluation
and iteration limits, and absolute step and objective tolerances.

The compiler links returned-struct `load` with explicit MAT variable names.
The target selects the locked SciPy dependency only for a generated closure
that calls the MAT reader or nearest scattered interpolation. The tested subset includes scalar nested structs,
real numeric arrays, logical arrays and char rows. MATLAB 7.3/HDF5 and
other unlinked MAT types require explicit support. Run
`coverage/verify_mat_read.py SCRATCH_DIRECTORY` to generate synthetic inputs
and verify the original DIC strain reader.

The shared image reader uses Qt codecs for supported RGB, grayscale and
binary PNG data. It preserves the tested numeric types and pixel order.
Codec availability is target-dependent. Indexed and alpha-channel images
remain outside the supported subset.

To reproduce the image comparison, use the MAT fixtures from
`verify_mat_read.py` and generate these files in a separate scratch directory
`out` using MATLAB R2025a.

```matlab
rgb = reshape(uint8(1:18), 2, 3, 3);
imwrite(rgb, fullfile(out, "rgb.png"));
imwrite(rgb, fullfile(out, "rgb.bmp"));
imwrite(rgb, fullfile(out, "rgb.tif"));
imwrite(rgb, fullfile(out, "rgb.jpg"), "Quality", 100);
imwrite(uint16([0 256 1024; 32768 65535 40000]), fullfile(out, "gray.png"));
imwrite(logical([1 0 1; 0 1 0]), fullfile(out, "mask.png"));
writelines(jsonencode(imread(fullfile(out, "rgb.jpg"))), ...
    fullfile(out, "jpeg-reference.json"));
```

Run `coverage/verify_image_input.py IMAGE_FIXTURES MAT_FIXTURES` from
the locked build environment with this tool directory on `PYTHONPATH`.

The target links explicit-size `jet` and the shared `labkit.image`
`im2double`, `ensureRgb` and `rgb2gray` operations for supported real
image arrays. `coverage/verify_image_colors.py` compares generated calls
with MATLAB palette, luma, channel and normalization results.

The compiler links MATLAB dimension queries, multi-output `size`,
Cartesian image reads, real array rounding and real scalar `linspace`.
`coverage/verify_mask_resize.py` exercises the unchanged DIC mask and
nearest-neighbor resize code against synthetic MATLAB references.

The compiler also links normalized floating-point RGB/HSV conversion,
numeric tensor reshape/repetition, floating-point page assignment and the
observed scalar integer saturation behavior. The original DIC reference
enhancement is checked by `coverage/verify_image_enhancement.py`.
A numeric or logical scalar has one row and one column. For example, `x(:,[1 end])` reads a two-element row of the same class as `x`. Two-subscript reads and existing-element assignments on dense numeric or logical tensors fold trailing dimensions into the second subscript in column-major order. In this form, `end` in the final position uses the folded extent. Complex arrays can pass through translated function arguments, including FFT spectra stored in a scalar struct.

Run `PYTHONPATH=. uv run --locked python coverage/verify_reductions.py` to check cumulative sums, cumulative products, integer saturation and `prod` over explicit dimensions, the default dimension and all elements, including NaN omission. This probe also checks column accumulation with `@min` or `@max`, where empty groups retain zero and occupied groups start from their own values. Run `coverage/verify_struct_index.py` in the same environment for field assignment into empty numeric, logical and cell arrays and indexed structure growth.

MAT export with the literal `save(destination, "-struct", "localStruct")` form writes fields as top-level variables. The packager includes the locked MAT object profile for this form so runtime field values such as MATLAB strings retain their class. File-based `whos` accepts explicit variable names.

For linear and nearest `interp2` on increasing rectilinear axes, matching
query arrays specify individual points. Opposite row and column vectors
(or a vector and scalar) specify a Cartesian grid with X along columns.
Both queries need matching floating-point precision. Single-precision
sample values produce single-precision output. The shared runtime also links
same-size 2-D convolution with a row or column kernel, and indexed RGB
conversion for sampled matrix inputs. `coverage/verify_grid_math.py` compares
the original DIC linear resize and Gaussian smoothing with MATLAB.

DIC Postprocess compiles the nearest-scattered strain fill and complete
overlay calculation. The verified nearest contract uses finite unique
two-dimensional sample coordinates and selects the last supplied sample
on an equal-distance tie. Degenerate sample layouts return the native
empty result, which the original DIC assignment can surface as a size
error. `coverage/verify_nearest_fill.py` compares the original fill and
complete overlay calculation with native synthetic references. The macOS source-only ZIP also passed hidden Qt import, generation, a
brightness edit, invalid-range clearing and PNG/CSV export.

The shared smoke tests use the synthetic DIC files in
`coverage/references/dic`. To regenerate them, create a scratch directory
`out` and put DIC Postprocess on the MATLAB R2025a path.

```matlab
exx = reshape(linspace(-.12, .12, 25), 5, 5);
strains = struct("plot_exx_ref_formatted", exx, ...
    "plot_eyy_ref_formatted", -.8 * exx, ...
    "roi_ref_formatted", struct("mask", true(5)));
data_dic_save = struct("strains", strains);
paths = struct("dicMat", fullfile(out, "synthetic_2mm.mat"), ...
    "referenceImage", fullfile(out, "reference.png"), ...
    "maskImage", fullfile(out, "mask.png"));
save(paths.dicMat, "data_dic_save", "-v7");
imwrite(reshape(uint8(mod(11 * (1:168), 240)), 7, 8, 3), paths.referenceImage);
imwrite(true(7, 8), paths.maskImage);
cache = dic_postprocess.sourceFiles.loadProjectInputs(paths, true);
project = dic_postprocess.initialData();
p = project.parameters;
for i = 1:2
    if i == 2
        p.brightness = .15;
    end
    [T, a, b] = dic_postprocess.analysisRun.prepareOutputs(cache, p);
    stem = fullfile(out, string(i));
    writetable(T, stem + "_summary.csv");
    dic_postprocess.resultFiles.exportOverlayImage(a, stem + "_exx.png");
    dic_postprocess.resultFiles.exportOverlayImage(b, stem + "_eyy.png");
end
```

The tracked copy uses a generic MAT header and removes PNG time chunks.
Build and extract the DIC source ZIP. From the extracted bundle, run the
verifier with the absolute script and fixture directory paths.

```sh
QT_QPA_PLATFORM=offscreen uv run --locked --group mat python -c \
  'import runpy, sys; sys.argv.pop(0); runpy.run_path(sys.argv[0], run_name="__main__")' \
  VERIFY_DIC_BUNDLE_PY FIXTURE_DIRECTORY
```

For the embedded DIC archive, run
`bash coverage/smoke_runtime_bundle.sh DIC_RUNTIME_ZIP FIXTURE_DIRECTORY`
from this tool directory. The check relocates the extracted bundle,
starts the launcher from a different directory, and runs the DIC workflow
using the bundled Python and an empty home. It passed on macOS ARM64 and
Ubuntu 24.04.5 ARM64. On Ubuntu the full workflow also passed in a network
namespace with no active interfaces.

The declaration evaluator executes the repository-owned
`labkit.image.fileDialogFilter` and `labkit.thermal.fileDialogFilter` source
within its pure option-parser subset. App plans carry the actual filter
rows, and the manifest fingerprints any SDK source the plan evaluated.
`coverage/verify_declaration_filters.py` compares the default and
`IncludeAll` cases against MATLAB.

Generated presenters can compose Snapshot fragments with `include` and
stage a single-line `windowSubtitle` with the same update as the other
operations. The compiler also supports rectangular cell literals for
table data and scalar-delimiter `strjoin` for string vectors and cells of
character rows. `coverage/verify_snapshot_include.py` exercises valid
composition, duplicates, invalid fragments and hidden Qt presentation.

The Python target resolves the literal `isMATLABReleaseOlderThan("R2025a")`
graphics compatibility check to false. Staged exports support SVG and
`Padding="figure"`, the newer APIs selected by this check. Other release
queries currently produce a source-located compiler diagnostic.

The compiler links scalar `compose` formatting and one-conversion
vector formatting for supported printf conversions. The image SDK
display-name adapter uses the shared `fileparts` semantics.
`coverage/verify_focus_presentation.py` also runs the original Focus
Stack empty-state presenter. Focus Stack uses the shared Turbo palette for
its index and confidence maps and builds directly from the MATLAB source. The
source bundle test checks folder import, exact-tie fusion, the fused image, the
index image and the summary CSV. It also replaces the source folder with two
synthetic planes of complementary detail and checks the full focus-index
map and exported coverage against MATLAB R2025a. Focus Stack remains
outside the verified release catalog pending focus-index parity
for nearly tied scores. To reproduce the selection sensitivity, add the repository root, Focus Stack App root and
`coverage` to the MATLAB path and call `focusNearTieReference(output)`.
Pass the resulting JSON to `verify_focus_presentation.py --near-tie` in
the Python validation environment. This checks fusion and confidence at
the existing differential tolerance and reports focus-index and coverage
differences. On R2025a and macOS ARM64 the fixture disagreed at 16 of
713 pixels, with MATLAB confidence below 2.5e-16 at those pixels.

Call `focusNearTieReference(output, convolutionReference)` with a second
MAT path to record exact double inputs and outputs for each numerical step.
Pass that file as `--kernels convolutionReference` alongside `--near-tie`.
The diagnostic gives each Python operation its native inputs to distinguish
local roundoff from accumulated error. On the same R2025a and macOS ARM64
fixture, linear interpolation and squaring were exact given native inputs.
The Gaussian convolution differed by at most 1.11e-16 and the box mean by
4.16e-17. These results leave the existing index and coverage acceptance
criteria in place.

The target supports a scaled image with explicit color limits and a
numeric colormap, plus a side colorbar with a label. The axes adapter
shares its hold state with `NextPlot` for `add` and `replace`;
the FLIR source renderer uses this to overlay readings on its raster.
The axes adapter also supports `linkaxes` in `x`, `y`, `xy`, and `off` modes
for linear rulers in one renderer. Linked limits follow zoom on either
axis. Y linking requires one Y ruler per axes. Numeric
`dataTipTextRow` vectors with default formatting are exposed as hover
tips on the corresponding curve samples in the Qt plot.
The source-linked ECG detector exercises local, Pan–Tompkins, streaming
QRS and automatic selection with synthetic pulse times and inverted inputs.
Generate a MATLAB reference with `ecgPeaksReference(output)` (repository
root and `coverage` on the MATLAB path), then pass that JSON to
`verify_ecg_peaks.py` for sample, amplitude, score and threshold comparison.
For FIR and ROI preparation, add the ECG Print source root as well and
call `ecgPreparationReference(output)`. Use its JSON with
`verify_ecg_preparation.py` to compare coefficients and prepared samples
at 200, 1000 and 2000 Hz. The verifier also uses the independent Butterworth
oracle from the MATLAB scientific spec. `verify_ecgnext.py` checks the
source-linked extraction and analysis against the independent FDA noise
reference, including sample attribution and per-beat amplitude and SNR.
The optional MAT object profile includes ECG Print. Its packaged workflow
checks recording import, analysis, variable export cancellation and both
MAT exports of the same duration timetable with
column units and metadata. Run `verify_ecg_timetable.py`
in the builder's MAT object environment with `--output PATH.mat`, then
run `verifyEcgTimetable` on both PATH.mat and PATH-variable.mat with `coverage` on the MATLAB path.
The shared
`coverage/verify_scaled_image.py` fixture checks color bins, image
orientation, hidden axes decorations, and colorbar removal.

The source evaluator supports named workspace pages, initial selection,
and page heading contexts. Qt applies the heading context through the
page's Snapshot text operation. EIS renderer factory calls retain the
source file, returned nested symbol and arguments in the plan. The packaged EIS workflow exercises the linked factory.
`coverage/verify_workspace_pages.py` compares workspace nodes with native
EIS and ECG Print plans and exercises the Qt page behavior.

File panels with a source-record `Bind` can omit `SelectionBind`.
Their events carry row indices, and the selected rows stay local to
the Qt list. `coverage/verify_unbound_file_panel.py` writes a synthetic
App to a supplied scratch directory and exercises import, selection,
remove and clear. Generated presenters also link Snapshot limits
on chained helper results.

The compiler links one lexical level of nested MATLAB functions.
Generated handles retain shared variables, preserve aliasing, and use
independent state for separate factory calls. Nested callbacks can
capture the declared CallbackContext. The compiler also links explicit
`tic`/`toc` elapsed timers. `coverage/verify_nested_functions.py` writes
a synthetic source fixture to a supplied scratch directory and checks
these capture and call rules. Stateful renderer factory binding into
Qt view transactions remains a separate capability.

Compiled callback logs accept structured `Attributes`. The target
validates scalar facts, controlled text, dimension objects and retained
size limits before emitting a record. The Qt logger retains accepted
attributes alongside the exception identifier and safe message.
`coverage/verify_log_attributes.py` exercises the generated path.
