function captureInstrumentPreview()
%CAPTUREINSTRUMENTPREVIEW Render synthetic NI-DMM readings without hardware.
    folder = string(getenv("LABKIT_PREVIEW_DIR"));
    assert(isfolder(folder) && getenv("LABKIT_GUI_TEST_MODE") == "hidden");
    definition = ni_dmm_recorder.definition();
    journal = labkittest.temporarySessionJournal(definition, folder);
    runtime = labkittest.createMatlabRuntime(definition, [], struct(), journal);
    cleanup = onCleanup(@() runtime.close());
    runtime.postEvent("preview.samples", @loadSamples);
    drawnow;

    labkittest.captureAppPreview(runtime.figureHandle(), "ni-dmm-recorder");
end

function state = loadSamples(state, context)
    buffer = context.getResource("nidmmBuffer");
    time = (1:300)' / 30;
    values = 100 + 0.4 * sin(time * 3) + 0.03 * cos(time * 22);
    buffer("plotTime_s") = time;
    buffer("plotValue") = values;
    buffer("plotTimestampUTC") = datetime(2000, 1, 1, TimeZone="UTC") + seconds(time);
    buffer("lastValue") = values(end);
    buffer("lastElapsed_s") = time(end);
    buffer("lastUnit") = "ohm";
    buffer("sampleCount") = numel(time);
    buffer("validCount") = numel(time);
    state = ni_dmm_recorder.recording.refreshState(state, context);
    assert(state.session.acquisition.validCount == buffer("validCount"));
end
