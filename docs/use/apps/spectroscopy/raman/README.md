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

1. Choose **Add spectra**, select the files and choose **Analyze selected**. An SPG contributes all members. Numbers before each title identify the file and member by position.
2. Under **Show**, choose the first trace. Choose the second under **Compare with**. Inspect the dashed background against the raw data. Check for saturation, isolated spikes and background curves that cut through broad bands.
3. Under **Processing**, set limits around a band covered by both spectra. Choose **Analyze selected** again after changing settings or inputs. A fresh analysis resets the view to all traces. Reanalyze after modifying a file on disk.
4. Compare **Corrected** to **Normalized**. Use **Stacked** to separate crowded lines. It scales each trace to its own range and offsets successive curves by 1.2. Only the corrected view preserves absolute intensity differences.
5. Check **Band comparison** for the strongest sample in the interval and **Peaks** for resolved candidates. A maximum at a band edge or a maximum without an accepted candidate deserves inspection. Use **Export results CSV** for all analyzed traces, including those hidden by the comparison controls.

## Prepare data

- For routine exchange use one CSV with a header such as `Shift_cm1,Before,After` when shifts match. Use separate files for different grids. Keep native files and acquisition metadata.
- CSV, TSV, TXT, DAT and the first sheet of XLSX or XLS accept one optional text header and complete numeric rows. The first column is Raman shift in cm⁻¹. Remaining columns are intensities in the source units. Supply at least five finite samples with strictly increasing or decreasing shifts. Descending data are reversed together. Steps must agree with their median within 1% to allow rounding.
- Native reading covers little-endian OMNIC Spectral Data File SPA and SPG traces with Raman unit codes 32 and 31, linear endpoints and single-precision intensities. The reader handles header, optional member title and intensity blocks in that order. See the [SpectroChemPy OMNIC reader](https://github.com/spectrochempy/spectrochempy/blob/master/src/spectrochempy/core/readers/read_omnic.py) for related format interpretation. Other block layouts, encodings and instrument families may differ. Check labels and endpoints against the instrument. Export numeric text if a variant fails.
- A malformed selected input interrupts the run. Isolate that file and correct the source. For short records reduce the smoothing window. Keep results outside input folders when using **Add tree**.

## How the measurements are made

The stages follow the separation of preprocessing and measurement used in [RamanSPy, Analytical Chemistry (2024)](https://doi.org/10.1021/acs.analchem.4c00383). The numeric defaults are starting points for fingerprint spectra sampled near 0.5 cm⁻¹ per point. They are empirical choices. Review them for each instrument, sample and grid.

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
