# Release publication

Read only for release notes, release dispatch, publication, or asset verification. Use `docs/develop/release.md` for the supported release contract. A PR merge does not itself request a release.

## Coverage

Treat release notes as a complete tag-to-tag reader summary. Identify the
immediately preceding published GitHub Release rather than assuming the nearest
tag or latest merged PR is the baseline, verify both tag targets and ancestry,
and inspect the complete `<previous-published-tag>..<release-tag>` log and
changed paths. Inventory every structured Change record and every App, facade,
or launcher version transition in that range, then classify each user-visible
addition, change, retirement, compatibility condition, and user action under
Highlights, Fixes, or Upgrade Note. Record non-user-visible classifications in
the release work record, not the public notes.

Draft from that inventory and reconcile each item against the tagged source,
current manuals, and Change records; do not reconstruct release scope from one
PR body, merge subject, or memory. Normalize GitHub Markdown before writing.
After creating or editing the Release, read back its title, tag, body, state,
and assets and repeat the inventory-to-body comparison. A valid tag and asset
do not compensate for an incomplete user-facing summary.


## Version and publication constraints

- Use the root version policy and the release manual for component transitions,
  current manuals and Change records. Keep one published GitHub Release per
  version and no parallel changelog.
- New release tags are `vX.Y.Z`; do not rename published legacy tags. Release
  titles contain only `VX.Y.Z` with an uppercase `V` and relevant `Highlights`,
  `Fixes`, `Upgrade Note`, and `Validation` sections.
- Treat release notes as a user-facing product summary, not a release audit.
  Describe observable behavior, affected workflows, compatibility, and actions
  a user may need to take. Do not publish commit or run identifiers, commands,
  test inventories, CI architecture, internal package movement, hashes, byte
  counts, or maintainer-only evidence; keep those in the PR, workflow record,
  or release asset verification.
- Start the manual `Release` workflow only after developer-led interactive App
  validation, successful required PR validation, and a successful lightweight
  `Continuous Integration` main-push run for the exact squash commit. It then
  creates the validated tag and a draft GitHub Release. Review its notes and
  asset before publishing; ordinary CI never creates tags, and CI runners never
  install optional Toolboxes.
- Verify all assets against the accepted release commit. Compare the MATLAB
  Launcher to its tag blob, check the Python Launcher archive built from the
  tag, and verify prebuilt archives against the release source. Compare sizes
  and SHA-256 digests before and after upload. Replace any mismatched asset
  without moving a published tag.
