function project = initialData()
% Starting values for fingerprint spectra on a roughly half-wavenumber grid.
project.sources = struct([]);
project.settings = struct("lambda", 2e7, "asymmetry", 0.01, "window", 21, ...
    "low", 1400, "high", 1490, "noiseFactor", 4, "minWidth", 7);
project.display = "Corrected";
project.markPeaks = true;
end
