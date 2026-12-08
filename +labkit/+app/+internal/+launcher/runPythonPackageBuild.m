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
environment = fullfile(root, "artifacts", "python-build-env");
uv = findUv();
if uv == ""
    report("Preparing the Python build environment. First setup needs internet access.");
    setupLog = fullfile(stage, "setup.log");
    if ispc
        setupArgs = [fullfile(getenv("SystemRoot"), "System32", "WindowsPowerShell", ...
            "v1.0", "powershell.exe"), "-NoLogo", "-NoProfile", "-NonInteractive", ...
            "-ExecutionPolicy", "RemoteSigned", "-File", fullfile(root, "launch.ps1"), "--prepare"];
    else
        setupArgs = ["/bin/sh", fullfile(root, "launch.sh"), "--prepare"];
    end
    status = runProcess(setupArgs, setupLog, environment, report, "Python environment setup");
    uv = findUv();
    if status ~= 0 || uv == ""
        error("labkit:launcher:PythonSetupFailed", ...
            "Python environment setup exited with status %d. %s", status, logTail(setupLog));
    end
end
request = fullfile(stage, "python-package.json");
log = fullfile(stage, "build.log");
result = fullfile(stage, "result.json");
if saveFolder == ""
    saveFolder = string(tempname(fullfile(root, "artifacts", "deployment")));
end
labkit.app.internal.launcher.writePythonPackageRequest(apps, target, request);
args = [uv, "run", "--locked", "--project", tool, "python", "-E", "-s", "-B", ...
    fullfile(tool, "package_labkit_app.py"), "--request", request, ...
    "--output-dir", saveFolder, "--no-clobber", "--auto-profile", "--preflight", "--progress", ...
    "--result-file", result];
status = runProcess(args, log, environment, report, "Python build");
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

function status = runProcess(args, log, environment, report, activity)
command = processCommand(args, log, environment);
build = parfeval(backgroundPool, @execute, 1, command);
reported = 0;
started = tic;
while build.State ~= "finished"
    reported = reportOutput(log, reported, report, false);
    if toc(started) >= 25
        report(activity + " is running.");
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

function executable = findUv()
name = "uv";
directories = split(string(getenv("PATH")), pathsep);
if ispc
    name = "uv.exe";
    profileFolder = string(getenv("USERPROFILE"));
    directories = [directories; fullfile(profileFolder, ".local", "bin"); ...
        fullfile(profileFolder, "scoop", "shims")];
else
    profileFolder = string(getenv("HOME"));
    directories = [directories; fullfile(profileFolder, ".local", "bin"); ...
        "/opt/homebrew/bin"; "/usr/local/bin"; "/usr/bin"];
end
labkitHome = string(getenv("LABKIT_LAUNCHER_HOME"));
if labkitHome == "" && profileFolder ~= ""
    labkitHome = fullfile(profileFolder, ".labkit");
end
if labkitHome ~= ""
    directories = [fullfile(labkitHome, "bin"); directories];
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
executable = "";
if ~isempty(first)
    executable = choices(first);
end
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
% Secondary-runtime Launcher boundary: prepare and run the fixed LabKit Python build.
status = system(command);
end
