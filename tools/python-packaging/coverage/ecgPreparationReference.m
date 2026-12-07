function ecgPreparationReference(destination)
%ECGPREPARATIONREFERENCE Write anonymous ECG filter and resampling results.
    rates = [200 1000 2000];
    cases = cell(1, numel(rates));
    for index = 1:numel(rates)
        fs = rates(index);
        time = (0:3*fs).' / fs;
        values = sin(2*pi*10*time) + 0.2*sin(2*pi*60*time) + 0.2*sin(2*pi*800*time);
        signal = struct("time", time, "values", values, "fs", fs, "metadata", struct());
        [raw, filtered, preparation, detector] = ecg_print.analysisRun.prepareSignal(signal, [0.5 2]);
        cases{index} = struct("signal", signal, "raw", raw, "filtered", filtered, ...
            "detector", detector, "preparation", preparation, ...
            "fir", ecg_print.analysisRun.firDesign(fs, [5 20]));
    end
    writelines(jsonencode(cases), destination);
end
