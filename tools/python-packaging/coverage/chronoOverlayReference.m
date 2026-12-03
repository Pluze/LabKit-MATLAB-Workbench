function chronoOverlayReference(root, folder)
addpath(fullfile(root, "tests"), fullfile(root, "apps", "electrochem", "chrono_overlay"));
base = testfixtures.dta.file("chrono_chronopot_current_pulse_0p2ms.DTA");
files = ["pulse set.DTA", "pulseSet.DTA", "quiet.DTA"];
copyfile(base, fullfile(folder, files(1)));
lines = readlines(base);
offset = lines;
quiet = lines;
keep = true(size(lines));
for k = 1:numel(lines)
    row = regexp(lines(k), "^(\d+)\t([^\t]+)\t([^\t]+)\t([^\t]+)$", "tokens", "once");
    if ~isempty(row)
        offset(k) = join([string(row{1}), string(sprintf("%.12g", str2double(row{2}) + 0.125)), ...
            string(row{3}), string(row{4})], char(9));
        quiet(k) = join([string(row{1}), string(row{2}), string(row{3}), "0"], char(9));
    elseif startsWith(lines(k), ["ISTEP", "TSTEP"])
        keep(k) = false;
    end
end
writelines(offset, fullfile(folder, files(2)));
writelines(quiet(keep), fullfile(folder, files(3)));
paths = fullfile(folder, files);
items = chrono_overlay.sourceFiles.loadProjectItems(paths);
assert(items(3).alignTime_s == items(3).t_s(1));
cases = {[1 2], 2, 3};
options = chrono_overlay.initialData();
opts = options.parameters;
modes = ["Time (s)", "Time (ms)", "Sample #"];
records = cell(1, numel(cases));
fig = figure(Visible="off");
cleanFigure = onCleanup(@() delete(fig));
axesById = struct("voltage", axes(fig), "current", axes(fig));
for k = 1:numel(cases)
    fprintf("Overlay oracle %d/%d\n", k, numel(cases));
    selected = items(cases{k});
    writetable(chrono_overlay.resultFiles.buildOverlayExportTable(selected), ...
        fullfile(folder, "overlay_expected_"+k+".csv"));
    opts.xAxis = modes(k);
    opts.showLegend = k ~= 2;
    opts.showGrid = k ~= 2;
    opts.lineWidth = 1.2 + k/10;
    cla(axesById.voltage, "reset");
    cla(axesById.current, "reset");
    chrono_overlay.overlayPlot.draw(axesById, struct("items", selected, "options", opts));
    geometry = struct();
    for signal = ["voltage", "current"]
        ax = axesById.(signal);
        lines = flipud(findobj(ax, "Type", "line"));
        series = cell(1, numel(lines));
        for j = 1:numel(lines)
            series{j} = struct("x", lines(j).XData, "y", lines(j).YData, ...
                "width", lines(j).LineWidth, "color", lines(j).Color);
        end
        legendText = {};
        if ~isempty(ax.Legend) && ax.Legend.Visible == "on"
            legendText = cellstr(string(ax.Legend.String));
        end
        geometry.(signal) = struct("legend", {legendText}, "viewport", [ax.XLim ax.YLim], "title", string(ax.Title.String), ...
            "xLabel", string(ax.XLabel.String), "yLabel", string(ax.YLabel.String), ...
            "grid", ax.XGrid == "on" && ax.YGrid == "on", "lines", {series});
    end
    records{k} = struct("indices", {num2cell(cases{k})}, ...
        "options", opts, "plot", geometry);
end
delete(cleanFigure);
fid = fopen(fullfile(folder, "overlay-oracle.json"), "wt", "n", "UTF-8");
assert(fid >= 0);
cleanup = onCleanup(@() fclose(fid));
fprintf(fid, "%s\n", jsonencode(records, PrettyPrint=true));
end
