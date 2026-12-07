function [requestFile, buildCommand] = writePythonPackageRequest(apps, target)
%WRITEPYTHONPACKAGEREQUEST Save the checked sources for a separately run builder.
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
requestFile = string(tempname) + ".python-package.json";
writelines(jsonencode(request, PrettyPrint=true), requestFile, Encoding="UTF-8");
quote = string(char(39));
if ispc
    escaped = replace(requestFile, quote, quote + quote);
else
    doubleQuote = string(char(34));
    escaped = replace(requestFile, quote, quote + doubleQuote + quote + doubleQuote + quote);
end
buildCommand = "uv run --project tools/python-packaging --locked python " + ...
    "tools/python-packaging/package_labkit_app.py --request " + quote + escaped + quote;
end
