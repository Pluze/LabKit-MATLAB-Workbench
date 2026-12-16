# Keep primary actions and plot choices in view

```labkit-change
id: CHG-20261215-workbench-layout
date: 2026-12-15
type: feat
compatibility: compatible
component: labkit.app | 3.9.0 -> 3.10.0
component: labkit_launcher | 2.4.4 -> 2.4.5
component: labkit_DICPreprocess_app | 1.10.0 -> 1.11.0
component: labkit_Mark10Monitor_app | 2.4.2 -> 2.4.3
component: labkit_ECGPrint_app | 4.5.0 -> 4.5.1
component: labkit_NerveResponseAnalysis_app | 1.9.0 -> 1.9.1
component: labkit_ResponseReviewStats_app | 1.9.2 -> 1.9.3
component: labkit_Raman_app | 0.1.0 -> 0.1.1
component: labkit_VideoMarker_app | 1.11.0 -> 1.11.1
component: labkit_ROIAnalyzer_app | 1.3.0 -> 1.3.1
component: labkit_TTestWizard_app | 1.7.0 -> 1.7.1
component: labkit_BatchImageCrop_app | 1.12.0 -> 1.12.1
component: labkit_FLIRThermal_app | 1.9.2 -> 1.9.3
component: labkit_EMGReview_app | 1.2.0 -> 1.2.1
component: labkit_RHSPreview_app | 1.9.0 -> 1.9.1
component: labkit_FigureStudio_app | 0.12.2 -> 0.12.3
component: labkit_IontophoresisDesign_app | 1.1.0 -> 1.1.1
component: labkit_NIDMMRecorder_app | 1.3.1 -> 1.3.2
```

## Why

Long setup pages put frequent actions below the first screen. Plot selectors hid the available comparisons, and small labels made it difficult to distinguish page selection from the main task.

## What changed

The [App SDK](../../develop/framework/README.md) balances wrapped page rows, aligns navigation, distinguishes selected views from primary actions and displays plot modes as buttons. The [Launcher](../../use/apps/labkit-core/launcher/README.md) uses larger search and action rows.

[DIC Preprocess](../../use/apps/dic/dic-preprocess/README.md) separates image selection from registration and keeps pair saving in the header. [Mark-10 Monitor](../../use/apps/force-gauges/mark10-monitor/README.md) pairs start and stop. [ECG Print](../../use/apps/wearable/ecg-print/README.md) and [Nerve Response Analysis](../../use/apps/neurophysiology/nerve-response-analysis/README.md) put analysis in the header.

[Response Review](../../use/apps/neurophysiology/response-review-stats/README.md) and Nerve Response Analysis reflect the current mode on redraw. [Raman](../../use/apps/spectroscopy/raman/README.md) replaces empty axes with instructions and displays parameter guidance as text.

[Video Marker](../../use/apps/image-measurement/video-marker/README.md), [ROI Analyzer](../../use/apps/image-measurement/roi-analyzer/README.md), [T-Test Wizard](../../use/apps/statistics/ttest-wizard/README.md), [Batch Image Crop](../../use/apps/image-measurement/batch-crop/README.md) and [FLIR Thermal](../../use/apps/image-measurement/flir-thermal/README.md) separate source selection from editing. [EMG Review](../../use/apps/wearable/emg-review/README.md), [RHS Preview](../../use/apps/neurophysiology/rhs-preview/README.md) and [Figure Studio](../../use/apps/labkit-core/figure-studio/README.md) keep frequent actions in the header. [Iontophoresis Design](../../use/apps/wearable/iontophoresis-design/README.md) pairs polarity choices, [NI-DMM Recorder](../../use/apps/electrical-measurement/ni-dmm-recorder/README.md) pairs device actions and Mark-10 groups readout and zero controls in Read & zero.

## Impact

Users can reach analysis from other panels and compare plot modes without opening a menu.

## Compatibility and limits

Calculations, saved data and callback values are unchanged. Native widgets and font metrics differ by platform. Dense editors still scroll.
