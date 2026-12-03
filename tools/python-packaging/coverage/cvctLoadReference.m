function cvctLoadReference(root, output)
addpath(fullfile(root, "tests"));
source = testfixtures.dta.file("cv_cyclic_voltammetry_4cycle.DTA");
regular = fullfile(output, "cvct normal.DTA");
withoutRate = fullfile(output, "cvct missing rate.DTA");
copyfile(source, regular);
data = readlines(source);
writelines(data(~startsWith(data, "SCANRATE")), withoutRate);
bad = fullfile(output, "invalid DTA.DTA");
writelines("synthetic non-DTA input", bad);
paths = [regular, regular, withoutRate, withoutRate, regular, bad, fullfile(output, "missing.DTA")];
kinds = ["auto", "cvct", "auto", "cvct", "chrono", "cvct", "cvct"];
rows = cell(size(paths));
for k = 1:numel(paths)
    [item, status] = cvctLoadCall(paths(k), kinds(k));
    [~, name, extension] = fileparts(paths(k));
    status.filepath = name + extension;
    status.message = replace(status.message, string(output) + filesep, "");
    if status.ok
        item.filepath = status.filepath;
    end
    rows{k} = struct("expected", kinds(k), "item", item, "status", status);
end
writelines(jsonencode(rows), fullfile(output, "cvct-load.json"));
end
