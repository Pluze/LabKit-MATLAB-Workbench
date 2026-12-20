# Give save dialogs a safe starting folder and explicit cancellation

```labkit-change
id: CHG-20260623-output-file-selection
date: 2026-06-23
type: feat
compatibility: compatible
component: labkit.ui | 2.0.0 -> 2.1.0
```

## Why

Individual save callbacks passed proposed paths straight to the file chooser. An unavailable folder could prevent selection, and callers had to interpret several forms of cancellation.

## What changed

The UI facade supplied a common output file prompt that resolved the proposed folder, retained the suggested filename and returned an explicit cancellation result. Image and measurement workflows adopted it.

## Impact

Cancelling a save returned control to the App without constructing a path from the cancelled choice.

## Compatibility and limits

This was an additive UI 2.x operation. It did not select a file on the user’s behalf or change the contents of exported data.
