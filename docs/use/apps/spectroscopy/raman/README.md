# Raman

```labkit-page
id: app-raman
type: landing
audience: app-user
summary: Inspect fluorescence background, compare individual or grouped Raman spectra and export the numeric processing stages with band and peak measurements.
```

Use Raman to compare repeated acquisitions against each other or a substrate control. The App uses Base MATLAB. From the source checkout root, run

```matlab
addpath("apps/spectroscopy/raman")
labkit_Raman_app
```

![Two synthetic spectra with their fitted backgrounds and normalized peak positions](../../../../../tools/docs/assets/raman-workbench.webp)

## Compare two measurements

1. The plot area shows a prompt until results are available. Choose **Add spectra**, select the files and choose **Analyze selected**. An SPG contributes all members. Numbers before each title identify the file and member by position.
2. Under **Show**, choose the first trace. Choose the second under **Compare with**. Inspect the dashed background against the raw data. Check for saturation, isolated spikes and background curves that cut through broad bands.
3. Under **Processing**, read the guidance below each control and set limits around a band covered by both spectra. Choose **Analyze selected** again after changing settings or inputs. A fresh analysis resets the view to all traces. Reanalyze after modifying a file on disk.
4. Compare **Corrected** to **Normalized**. Use **Stacked** to separate crowded lines. It scales each trace to its own range and offsets successive curves by 1.2. Only the corrected view preserves absolute intensity differences.
5. Check **Band comparison** for the strongest sample in the interval and **Peaks** for resolved candidates. A maximum at a band edge or a maximum without an accepted candidate deserves inspection. Use **Export results CSV** for all analyzed traces, including those hidden by the comparison controls.

## Compare settings in the Parameter Playground

1. Analyze the files and select a spectrum with **Show**. **All spectra** previews the first analyzed trace. The other member in a pair stays outside the preview.
2. Open **Playground** from the workspace navigation. **Run** in the legend identifies the last analyzed setting. The App immediately shows two alternatives. Use **Vary** to change one parameter. Edit **Trial A** or **Trial B** and press Enter to recompute only the preview. Switching parameters or traces restores suggested trial values.
3. Inspect the band maximum in cm⁻¹, height and peak count in the legend. For stiffness, asymmetry and smoothing, the lower plot subtracts the run from each trial. For detection settings it places each accepted peak on a separate row for each setting. For either band limit it zooms to the integration intervals and the legend gives signed area.
4. If a trial is invalid, follow the guidance above the plots. Choose limits inside the measured grid. To keep a setting, enter it in **Processing** and choose **Analyze selected**. Trial edits alone leave the run and its CSV unchanged.

![A synthetic spectrum compared with smoothing off and a longer window. The difference plot shows the loss at the tallest peak.](../../../../../tools/docs/assets/raman-playground.webp)

## Prepare data

- For routine exchange use one CSV with a header such as `Shift_cm1,Before,After` when shifts match. Use separate files for different grids. Keep native files and acquisition metadata.
- CSV, TSV, TXT, DAT and the first sheet of XLSX or XLS accept one optional text header and complete numeric rows. The first column is Raman shift in cm⁻¹. Remaining columns are intensities in the source units. Supply at least five finite samples with strictly increasing or decreasing shifts. Descending data are reversed together. Steps must agree with their median within 1% to allow rounding.
- Native reading covers little-endian OMNIC Spectral Data File SPA and SPG traces with Raman unit codes 32 and 31, linear endpoints and single-precision intensities. The reader handles header, optional member title and intensity blocks in that order. See the [SpectroChemPy OMNIC reader](https://github.com/spectrochempy/spectrochempy/blob/master/src/spectrochempy/core/readers/read_omnic.py) for related format interpretation. Other block layouts, encodings and instrument families may differ. Check labels and endpoints against the instrument. Export numeric text if a variant fails.
- A malformed selected input interrupts the run. Isolate that file and correct the source. For short records reduce the smoothing window. Keep results outside input folders when using **Add tree**.

## How the measurements are made

The stages follow the separation of preprocessing and measurement used in [RamanSPy, Analytical Chemistry (2024)](https://doi.org/10.1021/acs.analchem.4c00383). The numeric defaults are starting points for fingerprint spectra sampled near 0.5 cm⁻¹ per point. They are empirical choices. Review them for each instrument, sample and grid.

### Choose settings in Processing

Read the notes below each control before changing the value. Start with one representative spectrum and a blank. Change one setting at a time, analyze again and compare peak positions and heights against the raw trace.

| Control | Evidence or trial values | What to check |
| --- | --- | --- |
| Stiffness λ | [Eilers and Boelens](https://prod-dcd-datasets-public-files-eu-west-1.s3.eu-west-1.amazonaws.com/dd7c1919-302c-4ba0-8f88-8aa61e86bb9d) suggest 10²–10⁹ as a broad search range. Try factors of ten. | Raise λ if the baseline cuts into broad peaks. Lower it if the background still curves after subtraction. |
| Asymmetry p | The same report suggests 0.001–0.1 for positive peaks. | Decrease p to give points above the baseline less influence. Too small a value can leave a positive offset. Increasing p can subtract part of the peaks. |
| Odd points | Published Raman examples include [11 points with a cubic](https://pmc.ncbi.nlm.nih.gov/articles/PMC13303631/) and [21 points with a quadratic](https://pmc.ncbi.nlm.nih.gov/articles/PMC7320044/). This App always uses a cubic when enabled. | Increase to reduce noise or decrease to resolve close peaks. A 21-point window spans 10 cm⁻¹ at 0.5 cm⁻¹ per step. |
| Lower and upper limits | The 1400–1490 cm⁻¹ example is specific to a target band. Choose endpoints inside every trace. | Raising the lower limit removes the low-shift side. Lowering the upper limit removes the high-shift side. Keep both shoulders and exclude competing peaks. The limits affect the band area, maximum and normalization. Peak detection still uses the full trace. |
| Prominence / noise | Try 3, 4 and 5 times the noise estimate on a blank and a positive control. | Higher values reject more noise but can miss weak peaks. Lower values admit more candidates. |
| Min width | Try 5–9 sample intervals only near 0.5 cm⁻¹ per step. For another grid divide the desired physical width by the step. | Raising the cutoff filters narrow spikes and can discard real sharp peaks. Lower it to retain sharper features. |

The last two ranges are App sensitivity checks. A [Raman study of spike detection](https://pubmed.ncbi.nlm.nih.gov/38355231/) illustrates why width and prominence matter. It does not establish universal cutoffs for this detector. Confirm reproducibility across replicates before assigning a peak.

### Background and smoothing

Asymmetric least squares (AsLS) minimizes the weighted sum of squared residuals plus λ times the sum of squared second differences of the background. Starting with unit weights, Raman performs 20 solves. For the next solve, points above the background get weight p and other points get 1 − p. Larger λ gives a stiffer baseline. Smaller p reduces the influence of positive peaks. Defaults are λ = 20,000,000 and p = 0.01. Set λ to zero to bypass subtraction. The method comes from [Eilers and Boelens, technical report (2005)](https://prod-dcd-datasets-public-files-eu-west-1.s3.eu-west-1.amazonaws.com/dd7c1919-302c-4ba0-8f88-8aa61e86bb9d) and uses the difference penalty described by [Eilers, Analytical Chemistry (2003)](https://doi.org/10.1021/ac034173t).

Subtract the background and fit a cubic by least squares over 21 samples by default. The first and last windows supply one-sided fitted endpoint values. Use zero to bypass smoothing or an odd length from 5 to 101 within the record length. Compare against zero when peaks are narrow. Smoothing can lower heights and merge adjacent peaks. See [Savitzky and Golay, Analytical Chemistry (1964)](https://doi.org/10.1021/ac60214a047).

### Bands and similarity

The default band is 1400–1490 cm⁻¹. The first largest smoothed corrected sample gives position and height. Trapezoidal integration over included samples gives signed area in source intensity units times cm⁻¹. Missing coverage or fewer than two in-band samples makes all three unavailable. Normalization divides by the band height only when positive. A weak reference band can amplify noise.

Pearson r uses the entire smoothed corrected record against the first visible trace. Equal lengths and pointwise shift differences below 1% of the reference step are required. Constant or mismatched traces give NaN. No alignment or resampling occurs. This view-dependent statistic is shown in the table only.

### Peak candidates

Estimate noise as 1.4826 times the median absolute deviation from the median of the smoothing residual. With smoothing disabled, use first differences divided by √2. This Gaussian scale estimate can be biased by correlated noise or real structure. The minimum prominence defaults to four times that estimate. A zero estimate removes the prominence floor.

Use positive [local maxima](https://www.mathworks.com/help/matlab/ref/islocalmax.html) with centered plateaus. On each side interpolate the nearest crossing half a prominence below the peak. Require both crossings and at least seven samples of separation by default. Rank by prominence within each trace. Width is reported in cm⁻¹ at half prominence. Overlapping peaks can have different widths from a fitted half-height measurement. These candidates have no assigned chemical identity or statistical significance.

## Export and reporting

The long CSV repeats source stem, spectrum label, band metrics, minimum prominence and settings for each shift. It includes raw, baseline, corrected, smoothed and normalized values. Rows with finite prominence carry candidate width and use the smoothed column as height. Blank or NaN measurements are unavailable. This results table has a different layout from the input matrix. Review source labels before sharing.

Report instrument calibration, laser wavelength and power, exposure, accumulation count, substrate, grid, settings and App version alongside the export. Compare replicates and controls under matched acquisition conditions. Verify conclusions under modest changes in stiffness and smoothing. Raman does not calibrate shifts, remove cosmic rays, fit overlapping components or establish material changes. See [Butler et al., Nature Protocols (2016)](https://www.nature.com/articles/nprot.2016.036) for experimental controls and preprocessing considerations.
