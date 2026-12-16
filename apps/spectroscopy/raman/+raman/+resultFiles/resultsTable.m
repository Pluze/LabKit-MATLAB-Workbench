function data = resultsTable(items,settings)
parts = cell(numel(items),1);
for k = 1:numel(items)
    t = items(k);
    n = numel(t.x);
    metrics = nan(n,2);
    metrics(t.peaks(:,1),:) = t.peaks(:,4:5);
    parts{k} = table(repmat(t.source,n,1),repmat(t.name,n,1),t.x,t.y,t.baseline, ...
        t.corrected,t.smooth,t.normalized,metrics(:,1),metrics(:,2), ...
        VariableNames=["Source","Spectrum","Shift_cm1","Raw","Baseline","Corrected", ...
        "Smoothed","Normalized","Prominence","Width_cm1"]);
    parts{k}.BandMax_cm1 = repmat(t.band(1),n,1);
    parts{k}.BandHeight = repmat(t.band(2),n,1);
    parts{k}.BandArea = repmat(t.band(3),n,1);
    parts{k}.MinProminence = repmat(t.threshold,n,1);
end
data = vertcat(parts{:});
names = fieldnames(settings);
for k = 1:numel(names)
    key = names{k};
    data.(key) = repmat(settings.(key),height(data),1);
end
end
