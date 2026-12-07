function signal = channelSignal(recording,channel,parameters)
%CHANNELSIGNAL Decode a channel and apply an explicitly selected sample clock.
%   signal = ecg_print.sourceFiles.channelSignal(recording,channel,parameters)
%   uses the file clock, a stream sample counter at the declared rate, or a
%   uniform row clock at the manually specified rate.
signal = labkit.biosignal.getChannel(recording,channel);
metadata = recording.metadata;
if isfield(metadata, 'manualSampleRateHz')
    fs = metadata.manualSampleRateHz;
    signal.time = (0:numel(signal.values)-1).' / fs;
    signal.fs = fs;
    signal.metadata.sampleClockHz = fs;
    signal.metadata.manualSampleRateHz = fs;
    return;
end
if isfield(metadata, 'streamSampleRateHz')
    fs = metadata.streamSampleRateHz;
elseif metadata.sourceKind ~= "biopac_acq" && string(parameters.timeUnit) == "samples"
    fs = parameters.fallbackFs;
else
    signal.time = signal.time - signal.time(1);
    return;
end
if ~isnumeric(fs) || ~isscalar(fs) || ~isreal(fs) || ~isfinite(fs) || fs <= 0
    error('ecg_print:InvalidSampleRate', 'Set the acquisition sample rate in Hz.');
end
signal.time = (signal.time - signal.time(1)) / fs;
signal.fs = signal.fs * fs;
signal.metadata.sampleClockHz = fs;
end
