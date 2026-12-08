# Release Policy

```labkit-page
id: develop-release
type: task
audience: maintainer
summary: Prepare and publish a LabKit release from an accepted main commit through semantic versioning, validation gates, and GitHub Releases.
```

[Development index](README.md) | [GitHub Releases](https://github.com/Pluze/LabKit-MATLAB-Workbench/releases) | [Deployment tool](tools/deployment.md) | [LabKit Launcher](../use/apps/labkit-core/launcher/README.md)

Use semantic versioning for public releases.

## Version Numbers

- Patch releases, such as `v2.1.1`, are for bug fixes that do not add user-visible capabilities.
- Minor releases, such as `v2.2.0`, are for user-visible features, workflow changes, or meaningful maintenance improvements.
- Major releases, such as `v3.0.0`, are for breaking changes or intentionally incompatible workflows.

If a commit marked as breaking, such as `feat!`, changes user workflow or app compatibility, choose a major version. If the implementation changes a user workflow without intentionally breaking compatibility, describe it in the release notes so launcher users can choose or roll back versions deliberately.

On a short-lived task branch created from current `origin/main`, choose each component's final version directly from the PR base, not from intermediate branch commits. A task branch may edit version metadata while work is evolving, but its merge-ready state must be exactly one semantic-version step from the mainline baseline: the next patch, the next minor with patch zero, or the next major with minor and patch zero. The PR describes that direct `main baseline -> PR final` transition. CI verifies existing App, facade, and launcher transitions before MATLAB setup. This prevents temporary branch versions from accumulating into artificial public version jumps. Maintain current user documentation with the same squash-oriented view: it describes the final branch behavior and one net compatibility transition, not the sequence of intermediate commits used to develop it.

## Tags

Use `vX.Y.Z` for new release tags, for example `v2.2.0`.

Do not rename or delete historical published tags only to normalize naming. If an older release used a different tag style, keep it for compatibility with existing links and user checkouts. Future releases should use `vX.Y.Z`.

Complete developer-led interactive App validation before starting a release. Then dispatch the `Release` workflow from `main`, provide the new version, and explicitly confirm that manual validation is complete. The exact main commit must already have a successful `Continuous Integration` push run. That lightweight run records policy success for the exact squash commit; the required PR gate validated the same file tree using the scope described in [Testing](testing.md). The release workflow verifies the exact-commit integration record instead of executing the MATLAB matrix again, then creates the annotated tag.

An invalid version, a non-`main` dispatch, a missing manual-validation confirmation, an existing tag or release, or the absence of a successful same-commit main CI run prevents tag creation. Ordinary push, pull-request, and documentation workflows never create release tags.

After the PR merge and its exact main-push CI complete, verify the accepted squash SHA, dependent PRs, and unmerged commits. Inspect and remove every linked worktree owned only by the accepted task, then delete its local branch. Confirm GitHub's automatic head-branch deletion removed the exact accepted remote head and delete that head explicitly if it remains. Fast-forward the clean primary checkout to the accepted `origin/main` commit and verify clean alignment. Preserve unrelated worktrees and branches, and stop rather than discard dirty or unaccepted work. Start later work from a new linked worktree based on a freshly fetched `origin/main`; do not recycle a merged branch, merge main back into it, or create a branch-sync commit.

```bash
gh workflow run release.yml --ref main \
  -f version=vX.Y.Z \
  -f manual_validation_confirmed=true
gh run watch
```

## GitHub Releases

Use the release title format:

```text
VX.Y.Z
```

The title contains only the uppercase `V` and three-part semantic version. The Git tag remains lowercase `vX.Y.Z`.

Use this note structure:

```text
## Highlights
- User-facing summary bullets.

## Fixes
- Bug fixes, if any.

## Upgrade Note
- Compatibility or upgrade guidance, if any. Mention app entrypoint or app
  requirement changes, launcher or app version bumps, and any LabKit facade
  contract version or supported-range changes.

## Validation
- Local and CI validation evidence.
```

Omit an empty section when it does not apply. Keep validation factual: name the supported MATLAB and operating-system coverage, relevant interactive checks, or other assurance a user can interpret.

Release notes are a user-facing product summary, not a release audit or a shortened PR description. Each statement should help a reader understand what changed in a supported workflow, whether an issue they experienced was fixed, whether existing work remains compatible, or what action an upgrade requires. Use App and workflow names that users recognize. Preserve safety warnings and breaking-change guidance even when they affect only custom App authors.

Do not publish commit or workflow-run identifiers, pull-request links, shell commands, test inventories, CI routing, internal package movement, file hashes, byte counts, or asset-verification procedure in release notes. Those details remain available in the PR review record, workflow record, and release asset checks. Lightweight change records retain only the reason, net change, impact, compatibility, and limits that help a human understand project changes. The `.github/RELEASE_NOTES_TEMPLATE.md` draft prompts the required reader-facing sections and must be rewritten for the actual release before publication.

To rehearse Python asset construction on a task branch, dispatch **Development Feedback** with `python_release_profile` set to `standard` or `mat-objects`. It runs the release builder and its package workflow tests on the same four native targets, then verifies all five ZIPs against the selected source revision. Download the ZIPs from the run artifacts within one day if you need to inspect or install them. The archives use `v0.0.0` as their rehearsal version. The rehearsal creates no tag or GitHub Release and the formal release retains its source, CI, and manual validation gates.

A formal release provides `labkit_launcher.m`, `LabKit-Python-Launcher.zip`, GitHub's native **Source code (zip)**, and one portable prebuilt `LabKit-Python-vX.Y.Z.zip`. The workflow builds and exercises the Python archive, verifies its manifest and locked payload against the exact accepted source, and stages both Launchers from the annotated tag. The GitHub-generated source archive already includes both root Launchers, the Python shell entry points, and the README, so the workflow uses that source download. Draft creation depends on successful Python build and verification. The workflow checks each uploaded asset's SHA-256 and byte count.

The workflow describes releases made from current source. Older tags retain their original asset lists. Check the selected tag's assets before linking to a Python download.

The default portable build includes the verified MAT object, FIG, and video workflows. Run `python3 tools/python-packaging/workflow_catalog.py --mat-objects` for its App list. Use the source Launcher or the existing CI rehearsal to produce an embedded Runtime ZIP on a supported target. The embedded selection is shown by adding `--with-runtime` to the catalog command. It excludes Video Marker because the locked video dependency carries separate codec binaries.

Automation stops at a draft. Before publishing, rewrite the notes for the actual release and confirm the tag, the source archive, both standalone Launcher downloads, and the prebuilt archive. Record the manual and CI evidence in the review record. Publication remains a separate developer decision.

The launcher version manager lists published releases only. Keep release titles and upgrade notes clear enough for users to select an older release when the newest build is unsuitable for their workflow.

## Changes And GitHub Releases

Each published LabKit version owns one GitHub Release whose version matches the tag exactly. GitHub Releases are the single user-facing source for highlights, compatibility, and upgrade guidance; do not mirror them under `docs/` or maintain an unreleased changelog or component-by-component timeline.

When a change bumps `labkit_launcher.m`, a `+labkit/**/version.m` facade, or an App's `AppVersion` metadata, update the current owning manual in the same task. Record the direct baseline-to-final version transition in one change record under `docs/changes/<year>/`. Keep the record to **Why**, **What changed**, **Impact**, and **Compatibility and limits**. The PR owns detailed validation and review evidence. At release time, curate the net reader-visible outcome from accepted Changes and the exact tag state into the GitHub Release without copying Change narratives or commit order.

Put the problem, constraints, accepted choice, and relevant rejected alternatives in the Change record's **Why** section. If a later change replaces that choice, add its Change ID as `supersedes` on the later record. This keeps the decision chain readable without a second history type.

Before tagging a release that adds, renames, or removes release-blocking guardrail tests, verify that the buildfile CI tasks still discover the intended suite and tag coverage. The workflow should call those build tasks through `matlab-actions/run-build` rather than maintaining long-lived test class selectors.

## Launcher Asset Reproducibility

Generate both launcher assets from the release tag, not from an editor buffer, copied file, or platform-dependent checkout. The MATLAB file and all Python Launcher entries come from the exact tag, with the executable permissions required by the shell entry points.

Use a tag-specific staging folder:

```bash
mkdir -p artifacts/release/vX.Y.Z
git show vX.Y.Z:labkit_launcher.m > artifacts/release/vX.Y.Z/labkit_launcher.m
bash .github/scripts/build_python_launcher_asset.sh vX.Y.Z artifacts/release/vX.Y.Z/LabKit-Python-Launcher.zip
```

Before upload, compare the staged launcher against the tag blob:

```bash
git show vX.Y.Z:labkit_launcher.m | shasum -a 256
shasum -a 256 artifacts/release/vX.Y.Z/labkit_launcher.m
shasum -a 256 artifacts/release/vX.Y.Z/LabKit-Python-Launcher.zip
wc -c artifacts/release/vX.Y.Z/labkit_launcher.m artifacts/release/vX.Y.Z/LabKit-Python-Launcher.zip
```

After creating the GitHub release, verify that the uploaded asset reports the same byte count and SHA-256 digest:

```bash
gh release view vX.Y.Z --json assets
```

If a Launcher asset digest or size differs from its tag-exported file, replace only the affected asset with that file. An asset replacement keeps the published tag unchanged.
