# Derive the public App total from Launcher discovery

```labkit-change
id: CHG-20261219-public-catalog-total
date: 2026-12-19
type: docs
compatibility: compatible
component: repository
```

## Why

A manually maintained total in the repository introduction could disagree with the Apps discoverable in the source tree.

## What changed

The introduction links to the App directory. Its generated page counts the public entries returned by Launcher discovery.

## Impact

Readers can see the current source catalog size alongside the workflow choices.

## Compatibility and limits

The total excludes private Apps and does not describe the contents of a particular released archive. Check the [App directory](../../use/apps/README.md) for runtime requirements.
