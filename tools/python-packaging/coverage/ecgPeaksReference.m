function ecgPeaksReference(destination)
%ECGPEAKSREFERENCE Export detector results for a synthetic pulse train.
    fs = 100;
    time = (0:1000).' / fs;
    values = 0.03 * sin(2*pi*1.5*time) + 0.01 * sin(2*pi*17*time);
    for pulse = 1:9
        values = values + exp(-((time-pulse)/0.025).^2);
    end
    reference.signal = struct("time", time, "values", values, "fs", fs, ...
        "name", "ECG", "displayName", "ECG", "metadata", struct());
    methods = ["local", "pan-tompkins", "qrs-streaming", "auto"];
    cases = cell(1, numel(methods));
    for index = 1:numel(methods)
        options = struct("method", methods(index), "polarity", "positive", ...
            "minDistanceSec", 0.5, "thresholdStd", 2);
        cases{index} = labkit.biosignal.detectEcgPeaks(reference.signal, options);
    end
    reference.cases = cases;
    writelines(jsonencode(reference), destination);
end
