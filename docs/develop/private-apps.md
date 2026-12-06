# Private Apps

```labkit-page
id: develop-private-apps
type: task
audience: maintainer
summary: Keep unpublished apps in local private workspaces while using LabKit's documented extension point and development contract.
```

[Development index](README.md) | [App development](app-authoring/app-development.md)

LabKit supports local private app workspaces for apps that should not be published in the public repository. This page documents only the public extension point, folder shape, and development contract. Private app names, workflow notes, data assumptions, validation details, and release notes belong in the private app repository itself.

## Repository And Mounting Model

A private app workspace is its own Git repository. It stores its App source and history and may keep local tests and manuals beside them. The public repository never owns, migrates, or validates those files.

For convenient local development, the independent repository may be checked out at the public checkout's ignored `private_apps/` mount point:

```text
LabKit-MATLAB-Workbench/
  apps/                  public apps tracked by this repository
  +labkit/               shared LabKit facades
  private_apps/          independent private Git repository, ignored here
    README.md
    tests/
    apps/
      <private_family>/
        <app_slug>/
          README.md
          HISTORY.md
          labkit_<PrivateAppName>_app.m
          +<app_slug>/
            definition.m
            +workbench/buildLayout.m
            initialData.m                       optional
            createSession.m                     optional
            +workbench/present.m                optional
            +sourceFiles/...                    as needed
            +analysisRun/...                    as needed
            +resultFiles/...                    as needed
```

That physical nesting is only a launcher mount; it does not make the private repository a folder owned by the public repository. The private repository may instead live anywhere and be registered through `LABKIT_PRIVATE_APP_ROOTS`. Each entry points either to a private repository root containing `apps/` or directly to its `apps/` folder. Separate entries with the platform path separator.

## Launcher Discovery

The launcher discovers:

- public app entry points under `apps/**/labkit_*_app.m`
- private app entry points under `private_apps/apps/**/labkit_*_app.m`
- private app entry points under `LABKIT_PRIVATE_APP_ROOTS`

Private entries appear in the app catalog with `Visibility` set to `private`. They launch like ordinary LabKit apps after the launcher adds the app folder to the MATLAB path.

The launcher can also package selected private Apps as MATLAB source for offline deployment. The generated zip preserves each private App under `private_apps/apps/...` and includes the packaged Launcher plus the deployment/profiling tool folders it uses. Private Apps discovered through `LABKIT_PRIVATE_APP_ROOTS` are copied into that same `private_apps/apps/...` package shape so the zip does not depend on the source machine's environment variable or private workspace path.

## Python Delivery

Run Python preflight on the private App folder before choosing **Python** or **Python with Runtime** in the Launcher. In the [Python deployment procedure](app-authoring/python-deployment.md#check-the-intended-build), use `--app-root` with the folder containing the App entry point. For command-based selection, register the checkout in `LABKIT_PRIVATE_APP_ROOTS` or pass `--private-root` with `--app`. Use `--with-runtime` during preflight when you intend to deliver an embedded runtime.

Keep the source, build request, diagnostics, and generated archive in the authorized workspace. Verify the extracted archive on the delivery platform with the private App’s own workflow and reference results. Public CI and release packages cover public Apps.

## Git Ownership

Create or clone the private repository independently, then choose either the ignored mount point or the environment-variable registration:

```bash
cd LabKit-MATLAB-Workbench
mkdir private_apps
cd private_apps
git init
git remote add origin git@github.com:<owner>/<private-repo>.git
```

The public LabKit repository ignores its `private_apps/` mount point, so a nested checkout remains a normal independent repository and is not added to public history, public release zips, or public CI. Do not use a submodule unless you intentionally want the public repository to record a private remote URL and commit pointer.

## Structure Rules

Private apps should follow the same app-owned package shape as public apps:

- keep one public entrypoint named `labkit_<PrivateAppName>_app.m`
- keep app workflow code under the owning `+<app_slug>/` package
- use one `definition.m` for product identity, version, requirements, layout, and references to optional capabilities
- start with only the entrypoint, definition, and semantic workbench layout
- bind callbacks and plot renderers directly on their owning layout controls; add `+workbench/present.m` only for dynamic visible state
- add one `initialData.m` only for durable App-owned state; keep create, validate, and version-aware migrate functions local to that file
- add root `createSession.m` only for App-specific transient reconstruction
- group workflow code by concrete user capability, such as `+sourceFiles`, `+analysisRun`, `+resultFiles`, or another app-owned domain package
- use shared LabKit facades such as `labkit.app.*`, `labkit.image.*`, `labkit.thermal.*`, `labkit.dta.*`, `labkit.rhs.*`, and `labkit.biosignal.*`

Do not add separate `requirements.m`, `version.m`, generic `+appLifecycle` or `+appState` packages, or per-version `migrateProjectVx.m` files. Supported legacy top-level MAT variables use explicit import functions declared by the project spec. See [Build a Complete App](app-authoring/complete-app.md) for a working file-by-file example and [Runtime and Lifecycle](framework/runtime.md) for every definition, project, session, action, presenter, and renderer field.

Do not put private app source under public `apps/`. Do not move private workflow formulas, private result schemas, private labels, or private data assumptions into `+labkit`.

## Private Documentation

The public repository should contain only this generic private-app structure guide. Put private app catalogs, SOPs, validation commands, sample notes, deployment notes, and release history in the private app repository.

Private app repositories own their own tests and validation runners. They do not need to add app-specific suites, fixtures, build tasks, or sample assets to the public LabKit repository. Private app internals may be looser than public apps when a local workflow needs it, but the launcher-facing surface should remain compatible with LabKit discovery and callable framework contracts: keep launch commands, definition-backed requirements, path setup, and private sample hygiene valid when the private workspace is present next to a public checkout.

Private repositories select and run their own focused local validation. They may reuse public `labkittest` helpers and App runtime test seams, but public changed-file planning, Code Analyzer gates, and CI scan only the public repository. The public repository does not discover private diffs, recognize an opt-in marker, or treat a mounted private workspace as part of its merge evidence.
