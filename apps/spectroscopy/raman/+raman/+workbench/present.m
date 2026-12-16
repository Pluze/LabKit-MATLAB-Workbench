function view = present(applicationState)
project = applicationState.project;
session = applicationState.session;
items = session.result;
labels = strings(1,0);
message = "Add spectra to begin.";
if ~isempty(session.files.Indices)
    message = "Choose Analyze selected to process the selection.";
end
if ~isempty(items)
    labels = string({items.name});
    if ~isequal(project.settings,session.settings) || ~isequal(session.files.Indices,session.indices) ...
            || ~isequal(labkit.app.source.paths(project.sources),session.paths)
        items = [];
        message = "Selection or settings changed. Analyze again.";
    else
        message = numel(items)+" spectra ready.";
    end
end
ready = ~isempty(items);
if ready && session.focus~="All spectra"
    items = items(ismember(labels,[session.focus,session.reference]));
    if items(1).name~=session.focus
        items = flip(items);
    end
end
view = labkit.app.view.Snapshot().choices("focus",["All spectra",labels]) ...
    .choices("reference",["None",labels]).enabled("analyze",~isempty(session.files.Indices)) ...
    .enabled("exportData",ready).enabled("focus",ready) ...
    .enabled("reference",ready && session.focus~="All spectra");
if ready && project.display=="Normalized"
    missing = sum(arrayfun(@(t) all(isnan(t.normalized)),items));
    if missing>0
        message = missing+" unavailable. Check band coverage and positive height.";
    end
end
[summary,peaks] = raman.workbench.tables(items);
model = struct("items",items,"mode",project.display,"markers",project.markPeaks, ...
    "message",message);
revision = string(jsonencode({session.revision,ready,project.display, ...
    find(labels==session.focus),find(labels==session.reference)}));
preview = [];
note = message;
if ready
    preview = session.preview;
    note = preview.note;
end
view = view.enabled("parameter",ready).enabled("trialA",ready).enabled("trialB",ready) ...
    .text("trialNote",note).renderPlot("trialPlot",struct("preview",preview,"low",project.settings.low,"high",project.settings.high), ...
    ViewRevision=string(jsonencode({session.revision,ready,find(labels==session.focus), ...
    session.parameter,session.trialA,session.trialB})));
view = view.text("status",message) ...
    .tableData("summary",summary,Columns=["Spectrum","Max (cm⁻¹)","Height","Area","Pearson r","Min prom.","Peaks"]) ...
    .tableData("peakTable",peaks,Columns=["Spectrum","Shift (cm⁻¹)","Height","Prominence","Width (cm⁻¹)"]) ...
    .renderPlot("spectra",model,ViewRevision=revision);
end
