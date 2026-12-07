function violations = findSecondaryRuntimeCalls(root, files)
%FINDSECONDARYRUNTIMECALLS Find direct non-MATLAB runtime entry points.
% Expected caller: runCodecheckReport. Every supplied MATLAB file is scanned.
% Shell boundaries require an exact file/count allowance plus a
% nearby marker. The NI-DMM adapter has exact file/count allowances plus one
% file marker. All other categories are zero-tolerance.

    rules = runtimeRules();
    allowances = shellAllowances();
    records = strings(numel(files) * numel(rules), 1);
    recordCount = 0;
    allowanceCounts = zeros(numel(allowances), 1);
    allowanceApplies = false(numel(allowances), 1);

    for file = string(files(:)).'
        source = fileread(file);
        relativeFile = repositoryRelativePath(root, file);
        allowanceApplies(string({allowances.File}) == relativeFile) = true;
        for ruleIndex = 1:numel(rules)
            [starts, matches] = regexp(source, rules(ruleIndex).Expression, ...
                "start", "match");
            for matchIndex = 1:numel(starts)
                line = 1 + count(string(source(1:starts(matchIndex) - 1)), newline);
                if isAllowedSecondaryBoundary(relativeFile, ...
                        rules(ruleIndex).Name, source, starts(matchIndex), ...
                        allowances, allowanceCounts)
                    allowanceIndex = findAllowance(relativeFile, ...
                        rules(ruleIndex).Name, allowances);
                    allowanceCounts(allowanceIndex) = ...
                        allowanceCounts(allowanceIndex) + 1;
                    continue;
                end
                recordCount = recordCount + 1;
                records(recordCount) = compose("%s:%d [%s] %s", ...
                    relativeFile, line, rules(ruleIndex).Name, ...
                    strip(string(matches{matchIndex})));
            end
        end
    end

    for allowanceIndex = 1:numel(allowances)
        if allowanceApplies(allowanceIndex) && ...
                allowanceCounts(allowanceIndex) ~= allowances(allowanceIndex).Count
            recordCount = recordCount + 1;
            records(recordCount) = compose( ...
                "%s [allowance] expected %d marked %s call(s), found %d", ...
                allowances(allowanceIndex).File, ...
                allowances(allowanceIndex).Count, ...
                allowances(allowanceIndex).Category, ...
                allowanceCounts(allowanceIndex));
        end
    end
    violations = records(1:recordCount);
end

function rules = runtimeRules()
names = ["java" "java-api" "java-runtime" "java-import" ...
    "python" "python-runtime" "shell" "shell-escape" "native" ...
    "dotnet" "ni-dotnet" "activex"];
expressions = [ ...
    "(?<!import )(?<![\w.])java\." ...
    "(?<![\w.])java(?:Method|Object|Array|classpath)\s*\(" ...
    "(?<![\w.])(?:usejava|javaaddpath|javarmpath)\s*\(" ...
    "(?<!\w)import\s+java\." ...
    "(?<![\w.])py\." ...
    "(?<![\w.])(?:pyenv|pyrun|pyrunfile|conda)\s*\(" ...
    "(?<![\w.])(?:system|unix|dos|perl)\s*\(" ...
    "(?m)^[ \t]*!" ...
    "(?<![\w.])(?:loadlibrary|calllib|mex)\s*\(" ...
    "(?<![\w.])NET\." ...
    "(?<![\w.])NationalInstruments\." ...
    "(?<![\w.])(?:actxcontrol|actxserver|actxGetRunningServer)\s*\(" ];
rules = struct("Name", cellstr(names), "Expression", cellstr(expressions));
end

function allowances = shellAllowances()
files = [ ...
    "+labkit/+app/+internal/+launcher/runPythonPackageBuild.m"
    "tests/+labkittest/plan.m"
    "tests/specs/tests/labkittest/TestCatalogSpec.m"
    "tests/specs/tools/maintenance/CleanLabKitArtifactsSpec.m"
    "+labkit/+nidmm/private/niDmmAvailability.m"
    "+labkit/+nidmm/private/niDmmAvailability.m"
    "+labkit/+nidmm/private/openNiDmmBackend.m"
    "+labkit/+nidmm/private/niDmmDiscovery.m"
    "+labkit/+nidmm/private/niDmmDiscovery.m"];
counts = [1; 2; 1; 1; 1; 3; 14; 1; 3];
categories = ["shell"; "shell"; "shell"; "shell"; ...
    "dotnet"; "ni-dotnet"; "ni-dotnet"; "dotnet"; "ni-dotnet"];
allowances = struct("File", cellstr(files), ...
    "Category", cellstr(categories), ...
    "Count", num2cell(counts));
end

function tf = isAllowedSecondaryBoundary(file, category, source, startIndex, ...
        allowances, allowanceCounts)
allowanceIndex = findAllowance(file, category, allowances);
if isempty(allowanceIndex) || ...
        allowanceCounts(allowanceIndex) >= allowances(allowanceIndex).Count
    tf = false;
    return;
end
if category ~= "shell"
    leading = extractBefore(string(source), min(strlength(string(source)) + 1, 600));
    tf = contains(leading, ...
        "Secondary-runtime facade boundary: user-installed NI .NET runtime.");
    return;
end
lineStart = find(source(1:startIndex - 1) == newline, 2, "last");
if numel(lineStart) < 2
    contextStart = 1;
else
    contextStart = lineStart(1) + 1;
end
context = string(source(contextStart:startIndex - 1));
if startsWith(file, "tests/")
    tf = contains(context, "Secondary-runtime test boundary:");
else
    tf = contains(context, "Secondary-runtime Launcher boundary:");
end
end

function index = findAllowance(file, category, allowances)
index = find(string({allowances.File}) == file & ...
    string({allowances.Category}) == category, 1);
end

function relative = repositoryRelativePath(root, file)
root = string(root);
file = string(file);
prefix = root;
if ~endsWith(prefix, filesep)
    prefix = prefix + filesep;
end
if startsWith(file, prefix)
    relative = extractAfter(file, strlength(prefix));
else
    relative = file;
end
relative = replace(relative, "\", "/");
end
