# Open streamed ECG recordings with the acquisition clock

```labkit-change
id: CHG-20261207-ecg-stream-import
date: 2026-12-07
type: feat
compatibility: compatible
component: labkit_ECGPrint_app | 4.3.1 -> 4.4.0
```

## Why

Streamed ECG CSVs contain timestamp and packet metadata alongside the waveform. The packet timestamp can repeat across many samples, so elapsed time depends on selecting the sample clock or the per-sample estimated timestamp.

## What changed

ECG Print recognizes the stream header and opens the raw ECG channel, using the declared acquisition rate when available. The sample-rate field displays the active rate and becomes editable when the user selects the manual override.

## Impact

Users can verify the rate before analyzing, or apply a known rate to any supported decoded recording.

## Compatibility and limits

The default mode uses automatic timing. Manual timing places the decoded samples on an evenly spaced grid in their original order. Use it when the acquisition rate is known and every row represents one sample.
