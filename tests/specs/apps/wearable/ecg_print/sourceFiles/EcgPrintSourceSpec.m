classdef EcgPrintSourceSpec < matlab.unittest.TestCase
    %ECGPRINTSOURCESPEC Specify recording import normalization and preview.

    methods (Test, TestTags = {'Contract:source', 'Env:headless'})
        function normalizesImportControlsAndMetadataStatus(testCase)
            numeric = ecg_print.sourceFiles.importOptions(2000, 3, 'No', '2', ...
                'milliseconds', '1, 3, 5');
            named = ecg_print.sourceFiles.importOptions(1000, 0, 'Auto', ...
                'time_s', 'Auto', 'LeadI; LeadII');
            recording = struct("metadata", struct("timeColumn", "time_s", ...
                "timeUnit", "seconds", "timeSource", "column", ...
                "timeRepair", struct("repairedBackwardCount", 3, ...
                    "largeGapCount", 1)));

            testCase.verifyEqual(numeric.fallbackFs, 2000);
            testCase.verifyEqual(numeric.headerLine, 3);
            testCase.verifyFalse(numeric.hasHeader);
            testCase.verifyEqual(numeric.timeColumn, 2);
            testCase.verifyEqual(numeric.signalColumns, [1 3 5]);
            testCase.verifyFalse(isfield(named, 'headerLine'));
            testCase.verifyEqual(named.signalColumns(:), {'LeadI'; 'LeadII'});
            testCase.verifyEqual(ecg_print.sourceFiles.importStatusText(recording, 2), ...
                ['2 channel(s) | time: time_s | unit: seconds | source: column | ' ...
                'repaired backward: 3 | large gaps: 1']);

            recording.metadata.detectedFormat = "biopac_text";
            recording.metadata.importFallbackUsed = true;
            recording.metadata.samplingNormalization = struct( ...
                "enabled", true, "resampledChannelCount", 2, ...
                "compressedGapCount", 1);
            testCase.verifyEqual(ecg_print.sourceFiles.importStatusText(recording, 2), ...
                ['2 channel(s) | format: biopac_text | parser fallback used | ' ...
                'time: time_s | unit: seconds | source: column | repaired backward: 3 | ' ...
                'large gaps: 1 | uniform sampling | resampled: 2 | compressed gaps: 1']);
        end

        function choosesStreamWaveformAndTheDeclaredOrEstimatedClock(testCase)
            % Packet clocks repeat here. Either clock chosen for ECG must retain
            % the four waveform samples and exclude numeric packet metadata.
            folder = testCase.applyFixture( ...
                matlab.unittest.fixtures.TemporaryFolderFixture).Folder;
            path = fullfile(folder, 'stream.csv');
            writeText(path, sprintf([ ...
                'sample_index,timestamp_us,timestamp_est_us,ecg_raw,flags,record_seq,sample_in_record\n' ...
                '10,4000,10000,7,0,1,0\n11,4000,12000,2,0,1,1\n' ...
                '12,8000,14000,9,0,2,0\n13,8000,16000,4,0,2,1\n']));
            parameters = ecg_print.initialData().parameters;

            estimated = ecg_print.sourceFiles.loadRecording(path, parameters, "");
            testCase.verifyEqual(estimated.channelItems, {'ecg_raw'});
            testCase.verifyEqual(estimated.signal.values, [7;2;9;4]);
            testCase.verifyEqual(estimated.signal.fs, 500, AbsTol=1e-9);
            testCase.verifyEqual(estimated.signal.time, (0:3)'/500, AbsTol=1e-12);

            writeText(fullfile(folder, 'metadata.json'), '{"config":{"ecg_rate_hz":512}}');
            [declared, status] = ecg_print.sourceFiles.loadRecording(path, parameters, "");
            testCase.verifyEqual(declared.signal.values, [7;2;9;4]);
            testCase.verifyEqual(declared.signal.fs, 512);
            testCase.verifyEqual(declared.signal.time, (0:3)'/512, AbsTol=1e-12);
            testCase.verifySubstring(status, "declared clock: 512 Hz");
        end

        function manualClockPreservesDecodedRowsAcrossTimestampIrregularities(testCase)
            % The irregular timestamps would otherwise resample these values.
            folder = testCase.applyFixture( ...
                matlab.unittest.fixtures.TemporaryFolderFixture).Folder;
            path = fullfile(folder, 'recording.csv');
            writeText(path, sprintf('time_s,ECG\n0,10\n0,20\n.003,5\n.010,40\n'));
            parameters = ecg_print.initialData().parameters;
            parameters.manualSampleRate = true;
            parameters.fallbackFs = 400;
            [cache, status] = ecg_print.sourceFiles.loadRecording(path, parameters, "");
            testCase.verifyEqual(cache.signal.values, [10;20;5;40]);
            testCase.verifyEqual(cache.signal.time, (0:3)'/400);
            testCase.verifyEqual(cache.signal.fs, 400);
            testCase.verifySubstring(status, "manual clock: 400 Hz");
        end

        function previewsNumberedHeaderLinesWithoutParsingTheWholeRecording(testCase)
            folder = testCase.applyFixture( ...
                matlab.unittest.fixtures.TemporaryFolderFixture).Folder;
            path = fullfile(folder, 'recording.csv');
            writeText(path, sprintf('time_s,LeadI\n0,1\n1,2\n'));

            lines = ecg_print.sourceFiles.previewFileHeader(path, 2);

            testCase.verifyEqual(lines, {'01: time_s,LeadI'; '02: 0,1'});
        end

        function previewsOnlySupportedTextFileExtensions(testCase)
            folder = testCase.applyFixture( ...
                matlab.unittest.fixtures.TemporaryFolderFixture).Folder;
            matPath = fullfile(folder, 'recording.mat');
            values = zeros(1, 250000);
            save(matPath, 'values');
            binaryPath = fullfile(folder, 'recording.bin');

            matLines = ecg_print.sourceFiles.previewFileHeader(matPath, 18);
            binaryLines = ecg_print.sourceFiles.previewFileHeader(binaryPath, 18);

            expected = ...
                {'Header preview is available only for delimited text recordings.'};
            testCase.verifyEqual(matLines, expected);
            testCase.verifyEqual(binaryLines, expected);
        end

        function boundsTextPreviewBytesAndLineLength(testCase)
            folder = testCase.applyFixture( ...
                matlab.unittest.fixtures.TemporaryFolderFixture).Folder;
            path = fullfile(folder, 'oversized.txt');
            writeText(path, repmat('x', 1, 100000));

            lines = ecg_print.sourceFiles.previewFileHeader(path, 18);

            testCase.verifySize(lines, [1 1]);
            testCase.verifyLessThan(numel(lines{1}), 300);
            testCase.verifySubstring(lines{1}, '[truncated]');
        end
    end
end

function writeText(path, contents)
file = fopen(path, 'w');
cleanup = onCleanup(@() fclose(file));
fprintf(file, '%s', contents);
clear cleanup
end
