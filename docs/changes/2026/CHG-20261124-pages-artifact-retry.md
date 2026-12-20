# Retry documentation deployment without rebuilding MATLAB output

```labkit-change
id: CHG-20261124-pages-artifact-retry
date: 2026-11-24
type: ci
compatibility: compatible
component: repository
```

## Why

A deployment interruption previously forced a new MATLAB documentation build even when the generated site had already been uploaded.

## What changed

The Pages workflow builds and uploads the site in one job. A dependent job deploys that artifact to the Pages environment.

## Impact

Maintainers can retry deployment using the retained output of a successful build.

## Compatibility and limits

The artifact must still be available. A source correction needs a new build, and a successful upload alone does not confirm publication.
