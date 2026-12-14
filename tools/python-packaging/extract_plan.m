function extract_plan(definition, sourceRoot, output, commit)
% Export a caller-supplied App definition with source-relative references.
referenceRoot = string(sourceRoot);
assert(isscalar(referenceRoot) && isfolder(referenceRoot), ...
    "Select the owning App source folder.");
entries = dir(fullfile(referenceRoot, "labkit_*_app.m"));
assert(isscalar(entries), "Select a source folder containing one App entrypoint.");
[~, command] = fileparts(entries.name);
assert(definition.Entrypoint == string(command), "App entrypoint does not match its Definition.");
plan = labkit.app.internal.contract.DefinitionInspector.platformPlan(definition);
assert(isempty(plan.Interactions), "Plot interactions have no experimental encoding.");
metadata = struct();
for field = ["AppId", "AppVersion", "Entrypoint", "Title", "DisplayName", ...
        "Family", "Updated", "Requirements", "CreateState", "RefreshState", ...
        "PresentWorkbench", "OnStart"]
    metadata.(field) = encode(definition.(field), referenceRoot);
end

for k = 1:numel(plan.Nodes)
    node = plan.Nodes(k);
    for field = ["ChildIds", "Capabilities", "AxisIds", "PageIds"]
        plan.Nodes(k).(field) = cellstr(node.(field));
    end
    plan.Nodes(k).Signals = cellfun(@(s) struct("Id", s.Id, ...
        "Signal", s.Signal, "PayloadClass", s.PayloadClass, ...
        "AcceptsPayload", s.AcceptsPayload, "Callback", encode(s.UpdateState, referenceRoot)), ...
        node.Signals, UniformOutput=false);
    try
        plan.Nodes(k).Renderer = encode(node.Renderer, referenceRoot);
    catch failure
        handle = functions(node.Renderer);
        if string(handle.type) ~= "nested"
            rethrow(failure);
        end
        source = string(handle.file);
        prefix = string(referenceRoot) + filesep;
        assert(startsWith(source, prefix), "Unresolved nested renderer source.");
        plan.Nodes(k).Renderer = struct("unlinked", true, ...
            "symbol", string(handle.function), "file", extractAfter(source, prefix), ...
            "reason", failure.message);
    end
    plan.Nodes(k).Configuration = encode(node.Configuration, referenceRoot);
end
order = get(groot, "DefaultAxesColorOrder");
document = struct("schema", 1, "commit", commit, "definition", metadata, ...
    "graphicsPalette", lines(size(order, 1)), "nodes", plan.Nodes, ...
    "appearance", labkit.app.internal.native.lightAppearance(), ...
    "layoutPolicy", labkit.app.internal.native.NativeAdapterValues.layoutPolicy());
fid = fopen(output, "wt", "n", "UTF-8");
assert(fid >= 0, "Could not write extraction output.");
cleanup = onCleanup(@() fclose(fid));
fprintf(fid, "%s\n", jsonencode(document, PrettyPrint=true));
end


function value = encode(value, root)
if isa(value, "function_handle")
    info = functions(value);
    assert(any(string(info.type) == ["simple", "scopedfunction"]), ...
        "Unsupported callback: %s (%s)", info.function, info.type);
    prefix = string(root) + filesep;
    file = string(info.file);
    if strlength(file) == 0
        file = string(which(info.function));
    end
    assert(startsWith(file, prefix), "Unresolved source for %s", info.function);
    value = struct("symbol", string(info.function), "file", extractAfter(file, prefix), "kind", string(info.type));
elseif isa(value, "labkit.app.event.ListSelection")
    value = struct("type", "ListSelection", "Ids", {cellstr(value.Ids)}, ...
        "Indices", value.Indices);
elseif iscell(value)
    value = cellfun(@(item) encode(item, root), value, UniformOutput=false);
elseif isstruct(value)
    fields = string(fieldnames(value));
    for k = 1:numel(value)
        for field = fields.'
            value(k).(field) = encode(value(k).(field), root);
        end
    end
elseif isnumeric(value) && any(~isfinite(value), "all")
    assert(isscalar(value) && value == Inf, "Unsupported nonfinite declaration value.");
    value = struct("nonfinite", "positiveInfinity");
elseif ~isstring(value) && ~ischar(value) && ~isnumeric(value) && ~islogical(value)
    error("Unsupported declaration value of class %s", class(value));
end
end
