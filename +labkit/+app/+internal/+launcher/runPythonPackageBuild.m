function archive = runPythonPackageBuild(root, apps, target, report, saveFolder)
%RUNPYTHONPACKAGEBUILD Run the fixed Python build CLI on a worker.
% Only the process command crosses the worker boundary. The client owns UI
% updates and keeps the request and log alive until the process has exited.
tool = fullfile(root, "tools", "python-packaging");
if ~isfile(fullfile(tool, "uv.lock"))
    error("labkit:launcher:PythonBuildUnavailable", ...
        "Python packaging requires the full LabKit source and its uv.lock.");
end
stage = string(tempname);
mkdir(stage);
cleanup = onCleanup(@() rmdir(stage, "s"));
request = fullfile(stage, "python-package.json");
log = fullfile(stage, "build.log");
result = fullfile(stage, "result.json");
if saveFolder == ""
    saveFolder = string(tempname(fullfile(root, "artifacts", "deployment")));
end
labkit.app.internal.launcher.writePythonPackageRequest(apps, target, request);
if ispc
    launcher = [fullfile(getenv("SystemRoot"), "System32", "WindowsPowerShell", ...
        "v1.0", "powershell.exe"), "-NoLogo", "-NoProfile", "-NonInteractive", ...
        "-ExecutionPolicy", "RemoteSigned", "-File", fullfile(root, "launch.ps1")];
else
    launcher = ["/bin/sh", fullfile(root, "launch.sh")];
end
args = [launcher, "--package-request", request, "--output-dir", saveFolder, "--result-file", result];
status = runProcess(args, log, report);
if status ~= 0 || ~isfile(result)
    error("labkit:launcher:PythonBuildFailed", ...
        "Python build exited with status %d. %s", status, logTail(log));
end
metadata = jsondecode(fileread(result));
archive = string(metadata.archive);
if ~isfile(archive)
    error("labkit:launcher:PythonBuildFailed", "The builder did not produce the reported archive.");
end
clear cleanup
end

function status = runProcess(args, log, report)
command = processCommand(args, log);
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
end

function detail = logTail(log)
detail = "No output from the worker process.";
if isfile(log)
    detail = string(fileread(log));
    detail = extractAfter(detail, max(0, strlength(detail) - 4000));
end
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

function command = processCommand(args, log)
quote = string(char(39));
if ispc
    values = quote + replace([args, log], quote, quote + quote) + quote;
    % Encode the invocation so cmd metacharacters and Unicode paths are preserved.
    script = "& " + strjoin(values(1:end-1), " ") + ...
        " 2>&1 | Out-File -Encoding utf8 -LiteralPath " + values(end) + newline + ...
        "exit $LASTEXITCODE";
    command = "powershell.exe -NoLogo -NoProfile -NonInteractive -EncodedCommand " + ...
        string(matlab.net.base64encode(unicode2native(char(script), "UTF-16LE")));
else
    escapedQuote = quote + string(char(34)) + quote + string(char(34)) + quote;
    values = quote + replace([args, log], quote, escapedQuote) + quote;
    command = strjoin(values(1:end-1), " ") + " > " + values(end) + " 2>&1";
end
end

function status = execute(command)
% Secondary-runtime Launcher boundary: prepare and run the fixed LabKit Python build.
status = system(command);
end
