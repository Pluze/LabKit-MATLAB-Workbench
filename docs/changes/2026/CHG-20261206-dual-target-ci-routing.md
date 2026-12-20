# Select MATLAB and Python validation independently

```labkit-change
id: CHG-20261206-dual-target-ci-routing
date: 2026-12-06
type: perf
compatibility: compatible
component: repository
supersedes: CHG-20261125-affected-app-validation
```

## Why

A change confined to the Python compiler or runtime triggered the full native MATLAB test matrix. A MATLAB App test that changes no product source also triggered Python builds. Separately, the macOS App shards had diverged in measured load, and Python probes repeatedly asked uv to check an environment already synchronized from the same lock.

## What changed

PR validation resolves the MATLAB and documentation scope independently of Python packaging. The existing MATLAB App catalog owns MATLAB App tests and the Python matrix owns the Python toolchain. macOS App CI uses three partitions and cost hints from two complete native runs. A two-partition refresh based on one run left the slowest partition on the critical path. Python source smoke runs its language and contract probes with the interpreter from the freshly synchronized, locked environment. Before a PR takes ownership, Python-toolchain-only branch pushes run all-public Python Preflight without starting MATLAB. The main push can inherit the successful PR's Python validation when source-tree and base fingerprints match accepted GitHub evidence.

## Impact

Owners can receive earlier CI feedback while preserving the combined validation for changes that affect both targets. The macOS matrix continues to run every App identity, and packaged workflow probes still exercise the package's own startup and dependency initialization.

## Compatibility and limits

Unknown paths and shared product changes retain full validation. The required CI Gate and release artifact checks still apply. A main push without matching, unexpired PR evidence runs the full Python matrix. Timing hints only affect assignment of tests to macOS jobs.

[Testing](../../develop/testing.md)
