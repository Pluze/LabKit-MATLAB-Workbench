# Select affected App checks from the complete pull request

```labkit-change
id: CHG-20261125-affected-app-validation
date: 2026-11-25
type: ci
compatibility: compatible
component: repository
```

## Why

A change confined to one App could start tests for unrelated products. Looking only at the latest commit could instead omit earlier changes on the branch.

## What changed

The pull request workflow classified the full proposed delta, distinguished governance text from executable changes and selected affected App checks for bounded MATLAB edits. Unrecognized impact retained broad validation.

## Impact

Reviewers could see why a focused or full run was selected. Development Feedback remained separate from required pull request evidence.

## Compatibility and limits

Selection changes which checks are required for a particular diff. Shared behavior and uncertain dependencies still need wider coverage. The [testing guide](../../develop/testing.md) describes current routing.
