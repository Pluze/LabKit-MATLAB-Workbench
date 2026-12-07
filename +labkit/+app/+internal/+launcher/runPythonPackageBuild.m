function archive = runPythonPackageBuild(root, apps, target, report)
%RUNPYTHONPACKAGEBUILD Run the fixed Python build CLI on a worker.
% Only the process command crosses the worker boundary. The client owns UI
% updates and keeps the request and log alive until the process has exited.
tool = fullfile(root, "tools", "python-packaging");
if ~isfile(fullfile(tool, "uv.lock"))
    error("labkit:launcher:PythonBuildUnavailable", ...
        "Python packaging requires the full LabKit source and its uv.lock.");
end
uv = findUv();
stage = string(tempname);
mkdir(stage);
cleanup = onCleanup(@() rmdir(stage, "s"));
request = fullfile(stage, "python-package.json");
log = fullfile(stage, "build.log");
result = fullfile(stage, "result.json");
output = fullfile(root, "artifacts", "deployment");
labkit.app.internal.launcher.writePythonPackageRequest(apps, target, request);
args = [uv, "run", "--locked", "--project", tool, "python", "-E", "-s", "-B", ...
    fullfile(tool, "package_labkit_app.py"), "--request", request, ...
    "--output-dir", string(tempname(output)), "--auto-profile", "--preflight", "--progress", ...
    "--result-file", result];
command = processCommand(args, log, fullfile(root, "artifacts", "python-build-env"));
build = parfeval(backgroundPool, @execute, 1, command);
reported = 0;
started = tic;
while build.State ~= "finished"
    reported = reportOutput(log, reported, report, false);
    if toc(started) >= 25
        report("Python build is running.");
        started = tic;
    end
    drawnow limitrate
    pause(0.2);
end
status = fetchOutputs(build);
reportOutput(log, reported, report, true);
if status ~= 0 || ~isfile(result)
    detail = "No output from the builder.";
    if isfile(log)
        detail = string(fileread(log));
        detail = extractAfter(detail, max(0, strlength(detail) - 4000));
    end
    error("labkit:launcher:PythonBuildFailed", ...
        "Python build exited with status %d. %s", status, detail);
end
metadata = jsondecode(fileread(result));
archive = string(metadata.archive);
if ~isfile(archive)
    error("labkit:launcher:PythonBuildFailed", "The builder did not produce the reported archive.");
end
clear cleanup
end

function reported = reportOutput(log, reported, report, finished)
if ~isfile(log)
    return
end
lines = splitlines(string(fileread(log)));
if ~finished
    % The child can still be writing the last line.
    lines(end) = [];
end
for index = (reported + 1):numel(lines)
    line = strtrim(lines(index));
    if line ~= ""
        report(line);
    end
end
reported = numel(lines);
end

function executable = findUv()
name = "uv";
directories = split(string(getenv("PATH")), pathsep);
if ispc
    name = "uv.exe";
    profileFolder = string(getenv("USERPROFILE"));
    directories = [directories; fullfile(profileFolder, ".local", "bin"); ...
        fullfile(profileFolder, "scoop", "shims")];
else
    directories = [directories; fullfile(string(getenv("HOME")), ".local", "bin"); ...
        "/opt/homebrew/bin"; "/usr/local/bin"; "/usr/bin"];
end
directories = directories(strlength(directories) > 0);
% Ignore relative PATH entries so the source folder cannot shadow uv.
if ispc
    directories = directories(matches(directories, ...
        regexpPattern("^[A-Za-z]:[\\/].*$")) | startsWith(directories, "\\"));
else
    directories = directories(startsWith(directories, "/"));
end
choices = fullfile(directories, name);
first = find(isfile(choices), 1);
if isempty(first)
    error("labkit:launcher:UvUnavailable", ...
        "Install uv and restart MATLAB with uv on PATH. See the LabKit Launcher guide.");
end
executable = choices(first);
end

function command = processCommand(args, log, environment)
quote = string(char(39));
if ispc
    uvPath = replace(fileparts(args(1)), quote, quote + quote);
    args = quote + replace(args, quote, quote + quote) + quote;
    assignment = "$env:UV_PROJECT_ENVIRONMENT=" + quote + ...
        replace(environment, quote, quote + quote) + quote;
    % Encode the PowerShell invocation for cmd.exe so neither cmd metacharacters
    % nor Unicode paths are interpreted before PowerShell receives the arguments.
    script = assignment + newline + "$env:Path=" + quote + uvPath + ";" + quote + ...
        "+$env:Path" + newline + "& " + strjoin(args, " ") + ...
        " 2>&1 | Out-File -Encoding utf8 -LiteralPath " + quote + ...
        replace(log, quote, quote + quote) + quote + newline + "exit $LASTEXITCODE";
    command = "powershell.exe -NoLogo -NoProfile -NonInteractive -EncodedCommand " + ...
        string(matlab.net.base64encode(unicode2native(char(script), "UTF-16LE")));
else
    escapedQuote = quote + string(char(34)) + quote + string(char(34)) + quote;
    values = quote + replace([environment, fileparts(args(1)), args, log], ...
        quote, escapedQuote) + quote;
    command = "UV_PROJECT_ENVIRONMENT=" + values(1) + " PATH=" + ...
        values(2) + ":" + string(char(34)) + "$PATH" + string(char(34)) + " " + ...
        strjoin(values(3:end-1), " ") + " > " + values(end) + " 2>&1";
end
end

function status = execute(command)
% Secondary-runtime Launcher boundary: run the fixed LabKit Python build CLI.
status = system(command);
end
