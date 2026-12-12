# Support

Use the launcher and app docs first:

- Choose the MATLAB or Python download in the [README](../README.md) and check [platform requirements](../docs/use/README.md#requirements).
- App commands, inputs, and expected outputs are listed in the [App catalog](../docs/use/apps/README.md).
- Development and validation commands are listed in [Testing](../docs/develop/testing.md).

## Report A Problem

Open a bug report when LabKit fails to launch, load data, run an app workflow, write an export, or pass a documented validation command.

Include:

- the app command or affected file
- how you got LabKit: release, latest launcher update, or git checkout
- MATLAB version and operating system
- the steps someone else can follow to see the same problem
- what you expected and what happened instead
- if clicking a control produces an error, copy the relevant redacted events from **LabKit ▾ → Diagnostics → Open Session Log...**
- if the App is unresponsive, inspect its saved session under `artifacts/logs/sessions/` and share the relevant redacted entries from `events-*.jsonl`
- for a Launcher startup problem, include the relevant redacted events from **Workbench tools → View Launch Log** when available

Do not upload raw lab files, identifying file names, subject names, device serials, local absolute paths, timestamps, or private experiment labels. Use synthetic or redacted examples.

## Request A Workflow Change

Open an app workflow request when you need a new import path, export, table, plot, option, or GUI flow. Describe the workflow in user terms: what files go in, what the user reviews, and what outputs should be produced.

## Contributing

For a scientific correction, include units, assumptions, and an independently checkable expected result. A synthetic input, a reference to a published method, or a precise description of an instrument format can be useful even without code. Documentation fixes and reproducible defects are welcome.

For public changes, follow the [development guide](../docs/develop/README.md) and [testing workflow](../docs/develop/testing.md). Keep a workflow-specific decision with its App. Extend a shared library when multiple workflows need the same contract. Use the pull request template and describe the checks you ran.

You can [maintain an independent App](../docs/develop/private-apps.md) in your own repository. Keep its implementation, data, tests, and distribution there. Public CI covers the public repository.
