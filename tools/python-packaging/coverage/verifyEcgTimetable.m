function verifyEcgTimetable(path)
%VERIFYECGTIMETABLE Validate the translated synthetic ROI MAT export.
    contents = load(path, "ecgAnalysisRegion");
    result = contents.ecgAnalysisRegion;
    time = [0; 0.00100000005; 0.002; 0.003; 0.004];
    assert(istimetable(result));
    assert(isequal(result.Properties.DimensionNames, {'AnalysisTime','Variables'}));
    assert(isequal(result.Properties.VariableNames, ...
        {'SourceTimeSeconds','RawSignal','FilteredSignal','DetectedPeak'}));
    assert(max(abs(seconds(result.AnalysisTime) - time)) <= eps(max(time)));
    assert(isequal(result.SourceTimeSeconds, 5 + time));
    assert(isequal(result.RawSignal, (1:5)') && isequal(result.FilteredSignal, (1:5)' / 2));
    assert(isequal(result.DetectedPeak, [false;false;true;false;false]));
    assert(isequal(result.Properties.VariableUnits, {'s','mV','mV',''}));
    assert(strcmp(result.Properties.Description, "Samples from the most recent ECG Print analysis region"));
    userData = result.Properties.UserData;
    assert(isequal(userData.Channel, "ECG") && isequal(userData.SignalUnit, "mV"));
    assert(userData.SampleRateHz == 1000 && isequal(userData.RequestedSourceTimeRangeSeconds, [5 5.004]));
    disp("PASS native ECG ROI timetable data, duration precision and metadata.");
end
