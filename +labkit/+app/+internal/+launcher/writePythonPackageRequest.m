function writePythonPackageRequest(apps, target, requestFile)
%WRITEPYTHONPACKAGEREQUEST Save the checked sources for the Python builder.
if ~any(target == ["python", "python-runtime"]) || isempty(apps)
    error("labkit:launcher:InvalidPythonPackageRequest", ...
        "Select checked Apps and a Python packaging target.");
end
entries = cell(1, numel(apps));
for index = 1:numel(apps)
    folder = string(apps(index).folder);
    command = string(apps(index).command);
    if ~isvarname(command) || ~isfile(fullfile(folder, command + ".m"))
        error("labkit:launcher:InvalidPythonPackageRequest", ...
            "Refresh the App list before preparing a request.");
    end
    entries{index} = struct("command", command, "root", folder);
end
request = struct("schema", 1, "target", target);
request.apps = entries;
writelines(jsonencode(request, PrettyPrint=true), requestFile, Encoding="UTF-8");
end
