function result = runDevelopmentFeedback(changedPathsFile, runName, routeFile, desktopOnly)
%RUNDEVELOPMENTFEEDBACK Run focused evidence for a branch push or pull request.
% The workflow owns range discovery. This adapter passes its exact path list
% to the existing semantic planner so a clean checkout never falls back to
% inspecting only HEAD^..HEAD.
arguments
    changedPathsFile (1, 1) string
    runName (1, 1) string = "development-feedback"
    routeFile (1, 1) string = ""
    desktopOnly (1, 1) logical = false
end
if exist(changedPathsFile, "file") ~= 2
    error("LabKit:DevelopmentFeedback:MissingChangedPaths", ...
        "Development feedback changed-path input does not exist.");
end
paths = strip(string(splitlines(fileread(changedPathsFile))));
paths = paths(strlength(paths) > 0).';
if isempty(paths)
    fprintf("Development feedback: no changed paths in the selected range.\n");
    result = [];
    return;
end
repositoryRoot = fileparts(fileparts(fileparts(mfilename("fullpath"))));
addpath(fullfile(repositoryRoot, "tests"));
cleanup = onCleanup(@() rmpath(fullfile(repositoryRoot, "tests")));
try
    plan = labkittest.plan(Profile="changed", ChangedPaths=paths);
catch exception
    if routeFile ~= "" && any(exception.identifier == ...
            ["LabKit:TestPlan:UnknownOwnership", "LabKit:TestLocation:UnknownSource"])
        fprintf("Full validation required: %s\n", exception.message);
        writelines("full", routeFile);
        result = [];
        return;
    end
    rethrow(exception)
end
platformBoundary = any(startsWith(paths, [ ...
    "+labkit/+nidmm/", "+labkit/+mark10/", "tools/deployment/"])) || ...
    any(ismember(paths, ["labkit_launcher.m", ...
        "+labkit/+app/+internal/+launcher/writePythonPackageRequest.m", ...
        "+labkit/+app/+internal/+launcher/runPythonPackageBuild.m"]));
if routeFile ~= ""
    % Facade consumer GUI journeys prove integration on Linux. Direct App
    % and native boundary changes also retain desktop coverage.
    roles = [plan.Classifications.Role];
    nativeChange = any(startsWith(roles, "app-")) || ...
        any(roles == "specification" & startsWith(paths, "tests/specs/apps/"));
    hasNativeEvidence = any(string({plan.Descriptors.Environment}) ~= "headless");
    route = "linux";
    if platformBoundary || (nativeChange && hasNativeEvidence)
        route = "desktop";
    end
    writelines(route, routeFile);
end
if desktopOnly && ~platformBoundary
    plan.Descriptors = plan.Descriptors([plan.Descriptors.Environment] ~= "headless");
    plan.Groups = plan.Groups([plan.Groups.Environment] ~= "headless");
    if isempty(plan.Descriptors)
        error("LabKit:DevelopmentFeedback:MissingDesktopEvidence", ...
            "Desktop validation requires native or path-isolated catalog evidence.");
    end
end
result = labkittest.run( ...
    Plan=plan, RunName=runName, ...
    ArtifactsRoot=fullfile(repositoryRoot, "artifacts", "test-results"));
clear cleanup
end
