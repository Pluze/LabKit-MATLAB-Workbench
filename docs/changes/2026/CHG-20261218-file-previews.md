# Inspect a file before processing a collection

```labkit-change
id: CHG-20261218-file-previews
date: 2026-12-18
type: feat
compatibility: compatible
component: labkit.app | 3.10.0 -> 3.11.0
```

## Why

Similar filenames make it difficult to identify the intended source.

## What changed

The shared file panel offers image thumbnails, numeric traces, header excerpts, file identity and a count of similarly numbered names. Users can return to the list or single filename without changing selection.

## Impact

Apps using the standard file panel gain the switch without changing their declarations.

## Compatibility and limits

Preview is optional. Bounded samples can miss data beyond a header, and available image codecs vary across runtimes.
