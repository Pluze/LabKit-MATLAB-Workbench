% Expected callers: App SDK session creation and ECG actions. Inputs are a
% recording path, durable import parameters, and preferred channel. Outputs
% are the decoded session cache and app-facing import status.
function [cache, importStatus] = loadRecording(filepath, parameters, preferredChannel)
    options = ecg_print.sourceFiles.importOptions( ...
        parameters.fallbackFs, parameters.headerLine, parameters.hasHeader, ...
        parameters.timeColumn, parameters.timeUnit, parameters.signalColumns);
    manual = isfield(parameters, 'manualSampleRate') && parameters.manualSampleRate;
    if manual
        validateattributes(parameters.fallbackFs, {'numeric'}, ...
            {'scalar', 'real', 'finite', 'positive'});
        options.resampleUniform = false;
    end
    [options, streamRate] = streamOptions(filepath, options, manual);
    [recording, status] = labkit.biosignal.readRecording(char(filepath), options);
    if ~status.ok
        error('ecg_print:ParseFailed', '%s', status.message);
    end
    if manual
        recording.metadata.manualSampleRateHz = parameters.fallbackFs;
    elseif ~isempty(streamRate)
        recording.metadata.streamSampleRateHz = streamRate;
    end
    channels = labkit.biosignal.listChannels(recording);
    if isempty(channels)
        error('ecg_print:NoChannels', ...
            'No numeric signal channels were found.');
    end
    channel = string(channels{1});
    if any(string(channels) == string(preferredChannel))
        channel = string(preferredChannel);
    end
    signal = ecg_print.sourceFiles.channelSignal(recording, channel, parameters);
    cache = ecg_print.sourceFiles.emptyCache();
    cache.filepath = string(filepath); cache.recording = recording;
    cache.signal = signal; cache.workingSignal = signal;
    cache.channelItems = channels;
    importStatus = ecg_print.sourceFiles.importStatusText( ...
        recording, numel(channels));
end

function [options, rate] = streamOptions(filepath, options, manual)
rate = [];
[folder, ~, extension] = fileparts(filepath);
if ~strcmpi(extension, ".csv") || isfield(options, 'headerLine') || ...
        (isfield(options, 'hasHeader') && ~options.hasHeader)
    return;
end
file = fopen(filepath, 'r', 'n', 'UTF-8');
if file < 0
    return;
end
closeFile = onCleanup(@() fclose(file));
header = "sample_index,timestamp_us,timestamp_est_us,ecg_raw,flags,record_seq,sample_in_record";
bytes = fread(file, strlength(header) + 8, '*uint8');
lineEnd = find(bytes == 10 | bytes == 13, 1);
if isempty(lineEnd)
    return;
end
line = native2unicode(bytes(1:lineEnd-1).', 'UTF-8');
if ~strcmpi(strtrim(erase(string(line), char(65279))), header)
    return;
end
if ~isfield(options, 'signalColumns')
    options.signalColumns = 'ecg_raw';
end
if isfield(options, 'timeColumn')
    return;
end
if manual
    options.timeColumn = 'sample_index';
    options.timeUnit = 'samples';
    return;
end

% The first timestamp belongs to the packet. The estimated timestamp is
% per sample and is the automatic clock when no acquisition rate is declared.
options.timeColumn = 'timestamp_est_us';
if isfield(options, 'timeUnit')
    return;
end
options.timeUnit = 'microseconds';
metadataPath = fullfile(folder, 'metadata.json');
if ~isfile(metadataPath)
    return;
end
metadata = jsondecode(fileread(metadataPath));
if ~isscalar(metadata) || ~isstruct(metadata) || ~isfield(metadata, 'config') || ...
        ~isscalar(metadata.config) || ~isstruct(metadata.config) || ...
        ~isfield(metadata.config, 'ecg_rate_hz')
    return;
end
declared = metadata.config.ecg_rate_hz;
if isnumeric(declared) && isscalar(declared) && isreal(declared) && ...
        isfinite(declared) && declared > 0
    rate = declared;
    options.timeColumn = 'sample_index';
    options.timeUnit = 'samples';
end
end
