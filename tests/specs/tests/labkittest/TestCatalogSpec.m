classdef TestCatalogSpec < matlab.unittest.TestCase
    %TESTCATALOGSPEC Verify catalog metadata and exact owner discovery.

    methods (Test, TestTags = {'Contract:system', 'Env:headless'})
        function appPartitionsCoverEveryIdentityExactlyOnce(testCase)
            % Oracle: four GUI identities and one isolation identity must
            % survive across disjoint partitions, including the odd tail.
            specsRoot = testCase.createFixtureTree([ ...
                "classdef ProbeSpec < matlab.unittest.TestCase", ...
                "    methods (Test, TestTags = {'Contract:system', 'Env:hidden-gui'})", ...
                "        function alpha(~), end", ...
                "        function beta(~), end", ...
                "        function gamma(~), end", ...
                "        function delta(~), end", ...
                "    end", ...
                "    methods (Test, TestTags = {'Contract:system', 'Env:path-isolated'})", ...
                "        function isolated(~), end", ...
                "    end", ...
                "end"]);
            whole = labkittest.plan(Profile="apps", SpecsRoot=specsRoot);
            first = labkittest.plan(Profile="apps", SpecsRoot=specsRoot, ...
                ShardIndex=1, ShardCount=2);
            second = labkittest.plan(Profile="apps", SpecsRoot=specsRoot, ...
                ShardIndex=2, ShardCount=2);
            expected = "ProbeSpec/" + ["alpha", "beta", "gamma", "delta", "isolated"];
            firstIds = string({first.Descriptors.Id});
            secondIds = string({second.Descriptors.Id});
            testCase.verifyEqual(sort(string({whole.Descriptors.Id})), sort(expected));
            testCase.verifyEqual(sort([firstIds secondIds]), sort(expected));
            testCase.verifyEmpty(intersect(firstIds, secondIds));
            testCase.verifyLessThanOrEqual(abs(numel(firstIds)-numel(secondIds)), 1);
            testCase.verifyEqual(first.Scope, "profile-shard");
            testCase.verifyEqual(whole.Scope, "full-profile");
            repeated = labkittest.plan(Profile="apps", SpecsRoot=specsRoot, ...
                ShardIndex=1, ShardCount=2);
            testCase.verifyEqual(string({repeated.Descriptors.Id}), firstIds);
            artifacts = testCase.applyFixture( ...
                matlab.unittest.fixtures.TemporaryFolderFixture).Folder;
            firstRun = labkittest.run(Plan=first, ArtifactsRoot=artifacts, RunName="first");
            secondRun = labkittest.run(Plan=second, ArtifactsRoot=artifacts, RunName="second");
            results = [firstRun.Results{:} secondRun.Results{:}];
            testCase.verifyEqual(sort(string({results.Name})), sort(expected));
            testCase.verifyTrue(all([results.Passed]));
            % Independent cost oracle: 20+1 and 18+2+1 are both 21.
            hints = struct("id", cellstr(expected), "seconds", {20, 18, 2, 1, 1});
            timingPath = fullfile(artifacts, "costs.json");
            fid = fopen(timingPath, "w");
            fprintf(fid, "%s", jsonencode(hints));
            fclose(fid);
            balancedFirst = labkittest.plan(Profile="apps", SpecsRoot=specsRoot, ...
                ShardIndex=1, ShardCount=2, ShardTimings=timingPath);
            balancedSecond = labkittest.plan(Profile="apps", SpecsRoot=specsRoot, ...
                ShardIndex=2, ShardCount=2, ShardTimings=timingPath);
            testCase.verifyEqual(string({balancedFirst.Descriptors.Id}), ...
                "ProbeSpec/" + ["alpha", "delta"]);
            testCase.verifyEqual(string({balancedSecond.Descriptors.Id}), ...
                "ProbeSpec/" + ["beta", "gamma", "isolated"]);
            % A new identity without a hint must still execute exactly once.
            fid = fopen(timingPath, "w");
            fprintf(fid, "%s", jsonencode(hints(1:4)));
            fclose(fid);
            unknownFirst = labkittest.plan(Profile="apps", SpecsRoot=specsRoot, ...
                ShardIndex=1, ShardCount=2, ShardTimings=timingPath);
            unknownSecond = labkittest.plan(Profile="apps", SpecsRoot=specsRoot, ...
                ShardIndex=2, ShardCount=2, ShardTimings=timingPath);
            testCase.verifyEqual(sort(string({unknownFirst.Descriptors.Id, ...
                unknownSecond.Descriptors.Id})), sort(expected));
            hints(1).seconds = 0;
            fid = fopen(timingPath, "w");
            fprintf(fid, "%s", jsonencode(hints));
            fclose(fid);
            testCase.verifyError(@() labkittest.plan(Profile="apps", ...
                SpecsRoot=specsRoot, ShardIndex=1, ShardCount=2, ...
                ShardTimings=timingPath), "LabKit:TestPlan:InvalidShard");
            testCase.verifyError(@() labkittest.plan(Profile="apps", ...
                SpecsRoot=specsRoot, ShardIndex=3, ShardCount=2), ...
                "LabKit:TestPlan:InvalidShard");
            testCase.verifyError(@() labkittest.plan(Profile="apps", ...
                SpecsRoot=specsRoot, ShardCount=6), "LabKit:TestPlan:InvalidShard");
            testCase.verifyError(@() labkittest.plan(Profile="headless", ...
                SpecsRoot=specsRoot, ShardCount=2), "LabKit:TestPlan:InvalidShard");
        end

        function catalogReturnsExactOwnerAndIdentity(testCase)
            descriptors = labkittest.catalog( ...
                "Owner", "tests/labkittest", ...
                "Contract", "system", ...
                "Environment", "headless");

            testCase.verifyNotEmpty(descriptors);
            testCase.verifyEqual(string({descriptors.Owner}), ...
                repmat("tests/labkittest", 1, numel(descriptors)));
            testCase.verifyTrue(all(contains(string({descriptors.Id}), ...
                "TestCatalogSpec/")));
        end

        function rerunsOneParameterizedIdentityInItsDeclaredEnvironment(testCase)
            specsRoot = testCase.createFixtureTree([ ...
                "classdef ProbeSpec < matlab.unittest.TestCase", ...
                "    properties (TestParameter)", ...
                "        Variant = struct('left', 1, 'right', 2)", ...
                "    end", ...
                "    methods (Test, TestTags = {'Contract:system', 'Env:hidden-gui'})", ...
                "        function proof(t, Variant)", ...
                "            t.verifyEqual(Variant, 2);", ...
                "            t.verifyEqual(getenv('LABKIT_GUI_TEST_MODE'), 'hidden');", ...
                "            t.verifyEqual(string(get(groot, 'DefaultFigureVisible')), string('off'));", ...
                "        end", ...
                "    end", ...
                "end"]);
            identity = "ProbeSpec/proof(Variant=right)";
            output = testCase.applyFixture( ...
                matlab.unittest.fixtures.TemporaryFolderFixture).Folder;

            result = labkittest.run(Id=identity, SpecsRoot=specsRoot, ArtifactsRoot=output);
            testCase.verifyEqual(string({result.Plan.Descriptors.Id}), identity);
            testCase.verifyEqual(result.Plan.Groups.Environment, "hidden-gui");
            testCase.verifyTrue(result.Results{1}.Passed);
            summary = jsondecode(fileread(fullfile(result.Artifacts.Folder, "summary.json")));
            testCase.verifyEqual(summary.tests, 1);
            testCase.verifyEqual(summary.failed, 0);

            testCase.verifyError(@() labkittest.plan(Id="ProbeSpec/proof", ...
                SpecsRoot=specsRoot), "LabKit:TestPlan:UnknownIdentity");
            testCase.verifyError(@() labkittest.plan(Id=lower(identity), ...
                SpecsRoot=specsRoot), "LabKit:TestPlan:UnknownIdentity");
            testCase.verifyError(@() labkittest.plan(Id=identity, Environment="hidden-gui", ...
                SpecsRoot=specsRoot), "LabKit:TestPlan:AmbiguousSelector");
        end

        function catalogAcceptsWindowsCaseVariantsInTheSpecificationRoot(testCase)
            if ~ispc
                return;
            end
            root = labkittest.setup();
            descriptors = labkittest.catalog( ...
                "SpecsRoot", upper(fullfile(root, "tests", "specs")), ...
                "Owner", "tests/labkittest", "Contract", "system", ...
                "Environment", "headless");

            testCase.verifyNotEmpty(descriptors);
            testCase.verifyEqual(string({descriptors.Owner}), ...
                repmat("tests/labkittest", 1, numel(descriptors)));
        end

        function catalogRejectsMissingMetadata(testCase)
            specsRoot = testCase.createFixtureTree([ ...
                "classdef ProbeSpec < matlab.unittest.TestCase", ...
                "    methods (Test, TestTags = {'Contract:system'})", ...
                "        function proof(~), end", ...
                "    end", ...
                "end"]);

            testCase.verifyError(@() labkittest.catalog("SpecsRoot", specsRoot), ...
                "LabKit:TestCatalog:InvalidMetadata");
        end

        function planRejectsMissingRequiredContract(testCase)
            testCase.verifyError(@() labkittest.plan( ...
                "Owner", "tests/labkittest", "Contract", "scientific", ...
                "Environment", "headless"), "LabKit:TestPlan:MissingContract");
        end

        function explicitPlanRunsEachExactIdentityOnce(testCase)
            specsRoot = testCase.createFixtureTree([ ...
                "classdef ProbeSpec < matlab.unittest.TestCase", ...
                "    methods (Test, TestTags = {'Contract:system', 'Env:headless'})", ...
                "        function proof(testCase), testCase.verifyTrue(true), end", ...
                "    end", ...
                "end"]);
            result = labkittest.run("Owner", "system/probe", ...
                "Contract", "system", "Environment", "headless", ...
                "SpecsRoot", specsRoot);

            testCase.verifyEqual(numel(result.Results), 1);
            testCase.verifyEqual(numel(result.Results{1}), 1);
            testCase.verifyFalse(any([result.Results{1}.Failed]));
        end

        function executorAcceptsItsOwnCompiledPlan(testCase)
            specsRoot = testCase.createFixtureTree([ ...
                "classdef ProbeSpec < matlab.unittest.TestCase", ...
                "    methods (Test, TestTags = {'Contract:system', 'Env:headless'})", ...
                "        function proof(testCase), testCase.verifyTrue(true), end", ...
                "    end", ...
                "end"]);
            plan = labkittest.plan("Owner", "system/probe", ...
                "Contract", "system", "Environment", "headless", ...
                "SpecsRoot", specsRoot);
            artifacts = testCase.applyFixture( ...
                matlab.unittest.fixtures.TemporaryFolderFixture).Folder;

            result = labkittest.run("Plan", plan, ...
                "ArtifactsRoot", artifacts, "RunName", "compiled-plan");

            testCase.verifyEqual(numel(result.Results), 1);
            testCase.verifyTrue(all(result.Results{1}.Passed));
        end

        function executorWritesOneRunCenteredArtifactSet(testCase)
            specsRoot = testCase.createFixtureTree([ ...
                "classdef ProbeSpec < matlab.unittest.TestCase", ...
                "    methods (Test, TestTags = {'Contract:system', 'Env:headless'})", ...
                "        function proof(testCase), testCase.verifyTrue(true), end", ...
                "    end", ...
                "end"]);
            fixture = testCase.applyFixture( ...
                matlab.unittest.fixtures.TemporaryFolderFixture);
            result = labkittest.run("Owner", "system/probe", ...
                "Contract", "system", "Environment", "headless", ...
                "SpecsRoot", specsRoot, "ArtifactsRoot", fixture.Folder, ...
                "RunName", "probe");

            testCase.verifyEqual(result.Artifacts.Folder, ...
                string(fullfile(fixture.Folder, "probe")));
            expected = ["manifest.json", "plan.json", "events.jsonl", ...
                "active-test.json", "junit.xml", "summary.json"];
            for k = 1:numel(expected)
                testCase.verifyEqual(exist(fullfile(result.Artifacts.Folder, ...
                    expected(k)), "file"), 2);
            end
        end

        function executorRetainsVisualEvidenceInsideTheRunArtifact(testCase)
            specsRoot = testCase.createFixtureTree([ ...
                "classdef ProbeSpec < matlab.unittest.TestCase", ...
                "    methods (Test, TestTags = {'Contract:system', 'Env:headless'})", ...
                "        function proof(testCase)", ...
                "            file = labkittest.visualEvidencePath('probe image', '.png');", ...
                "            imwrite(uint8(255 .* ones(2, 3, 3)), file);", ...
                "            testCase.verifyEqual(exist(file, 'file'), 2);", ...
                "        end", ...
                "    end", ...
                "end"]);
            fixture = testCase.applyFixture( ...
                matlab.unittest.fixtures.TemporaryFolderFixture);

            result = labkittest.run("Owner", "system/probe", ...
                "Contract", "system", "Environment", "headless", ...
                "SpecsRoot", specsRoot, "ArtifactsRoot", fixture.Folder, ...
                "RunName", "visual-probe");

            expected = fullfile(result.Artifacts.Folder, ...
                "visual-evidence", "probe-image.png");
            testCase.verifyEqual(exist(expected, "file"), 2);
        end

        function executorPublishesFailureDiagnosticsInJunit(testCase)
            specsRoot = testCase.createFixtureTree([ ...
                "classdef ProbeSpec < matlab.unittest.TestCase", ...
                "    methods (Test, TestTags = {'Contract:system', 'Env:headless'})", ...
                "        function proof(testCase)", ...
                "            testCase.assertTrue(false, 'actionable diagnostic marker')", ...
                "        end", ...
                "    end", ...
                "end"]);
            fixture = testCase.applyFixture( ...
                matlab.unittest.fixtures.TemporaryFolderFixture);

            testCase.verifyError(@() labkittest.run( ...
                "Owner", "system/probe", "Contract", "system", ...
                "Environment", "headless", "SpecsRoot", specsRoot, ...
                "ArtifactsRoot", fixture.Folder, "RunName", "failed-probe"), ...
                "LabKit:TestRun:Failure");

            junit = string(fileread(fullfile( ...
                fixture.Folder, "failed-probe", "junit.xml")));
            % A fatal assertion ends one test. JUnit must count one failure.
            testCase.verifySubstring(junit, 'failures="1" errors="0"');
            testCase.verifySubstring(junit, "actionable diagnostic marker");
            testCase.verifyFalse(contains(junit, ...
                '<failure message="Test failed"/>'));
        end

        function executorKeepsRelativeArtifactsReachableDuringTestExecution(testCase)
            specsRoot = testCase.createFixtureTree([ ...
                "classdef ProbeSpec < matlab.unittest.TestCase", ...
                "    methods (Test, TestTags = {'Contract:system', 'Env:headless'})", ...
                "        function proof(testCase), testCase.verifyTrue(true), end", ...
                "    end", ...
                "end"]);
            fixture = testCase.applyFixture( ...
                matlab.unittest.fixtures.TemporaryFolderFixture);
            previousFolder = pwd;
            cleanup = onCleanup(@() cd(previousFolder));
            cd(fixture.Folder);

            result = labkittest.run("Owner", "system/probe", ...
                "Contract", "system", "Environment", "headless", ...
                "SpecsRoot", specsRoot, "ArtifactsRoot", "relative-artifacts", ...
                "RunName", "probe");
            clear cleanup

            expected = fullfile(fixture.Folder, "relative-artifacts", "probe");
            testCase.verifyEqual(result.Artifacts.Folder, string(expected));
            testCase.verifyEqual(exist(fullfile(expected, "summary.json"), "file"), 2);
        end

        function progressPluginWritesHeartbeatForLongRunningTest(testCase)
            specsRoot = testCase.createFixtureTree([ ...
                "classdef ProbeSpec < matlab.unittest.TestCase", ...
                "    methods (Test, TestTags = {'Contract:system', 'Env:headless'})", ...
                "        function proof(testCase), pause(0.06), testCase.verifyTrue(true), end", ...
                "    end", ...
                "end"]);
            runFolder = fullfile(testCase.applyFixture( ...
                matlab.unittest.fixtures.TemporaryFolderFixture).Folder, "run");
            mkdir(runFolder);
            suite = matlab.unittest.TestSuite.fromFolder(specsRoot, ...
                "IncludingSubfolders", true);
            runner = matlab.unittest.TestRunner.withTextOutput("OutputDetail", "terse");
            plugin = labkittest.ProgressPlugin(runFolder, "HeartbeatSeconds", 0.01);
            cleanup = onCleanup(@() delete(plugin));
            runner.addPlugin(plugin);
            results = runner.run(suite);
            clear cleanup

            testCase.assertTrue(all([results.Passed]));
            testCase.verifySubstring(string(fileread(fullfile(runFolder, ...
                "events.jsonl"))), '"event":"heartbeat"');
        end

        function calculationFileRequiresItsBoundedContractClosure(testCase)
            specsRoot = testCase.createCapabilityFixture(true);

            result = labkittest.plan( ...
                "File", "apps/electrochem/cic/+cic/+analysisRun/computeCIC.m", ...
                "SpecsRoot", specsRoot);

            testCase.verifyEqual(string({result.Descriptors.Contracts}), ...
                ["scientific", "result", "presentation", "workflow"]);
            testCase.verifyEqual(string({result.Descriptors.Owner}), ...
                ["apps/electrochem/cic/analysisrun", ...
                "apps/electrochem/cic/resultfiles", ...
                "apps/electrochem/cic/workbench", ...
                "apps/electrochem/cic/workbench"]);
        end

        function multiContractRunWritesOneCompletePlanArtifact(testCase)
            specsRoot = testCase.createCapabilityFixture(true);
            fixture = testCase.applyFixture( ...
                matlab.unittest.fixtures.TemporaryFolderFixture);

            result = labkittest.run("File", ...
                "apps/electrochem/cic/+cic/+analysisRun/computeCIC.m", ...
                "SpecsRoot", specsRoot, "ArtifactsRoot", fixture.Folder, ...
                "RunName", "closure");
            plan = jsondecode(fileread(fullfile(result.Artifacts.Folder, "plan.json")));

            testCase.verifyEqual(numel(result.Results{1}), 3);
            testCase.verifyEqual(numel(result.Results{2}), 1);
            testCase.verifyEqual(numel(plan.reasons), 4);
            testCase.verifyEqual(numel(plan.tests), 4);
            % Three headless tests followed by one GUI test form a single run.
            folder = result.Artifacts.Folder;
            lines = readlines(fullfile(folder, "events.jsonl"));
            events = arrayfun(@jsondecode, lines(lines ~= ""));
            done = events(string({events.event}) == "test_done");
            testCase.verifyEqual([done.completed], 1:4);
            testCase.verifyEqual([done.total], [4 4 4 4]);
            active = jsondecode(fileread(fullfile(folder, "active-test.json")));
            testCase.verifyEqual([active.completed active.total], [4 4]);
        end

        function locateGivesAuthorsTheExactCapabilityInsertionFolders(testCase)
            locations = labkittest.locate( ...
                "apps/electrochem/cic/+cic/+analysisRun/computeCIC.m");
            root = labkittest.setup();

            testCase.verifyEqual(string({locations.Owner}), [ ...
                "apps/electrochem/cic/analysisRun", ...
                "apps/electrochem/cic/resultFiles", ...
                "apps/electrochem/cic/workbench", ...
                "apps/electrochem/cic/workbench"]);
            testCase.verifyTrue(all([locations.AuthorOwned]));
            testCase.verifyEqual(string({locations.Folder}), [ ...
                string(fullfile(root, "tests", "specs", "apps", "electrochem", "cic", "analysisRun")), ...
                string(fullfile(root, "tests", "specs", "apps", "electrochem", "cic", "resultFiles")), ...
                string(fullfile(root, "tests", "specs", "apps", "electrochem", "cic", "workbench")), ...
                string(fullfile(root, "tests", "specs", "apps", "electrochem", "cic", "workbench"))]);
        end

        function locateMapsPublicFrameworkFacadeToItsOwner(testCase)
            location = labkittest.locate("+labkit/+dta/loadFile.m");
            mark10 = labkittest.locate("+labkit/+mark10/readSample.m");
            nidmm = labkittest.locate("+labkit/+nidmm/readSample.m");
            root = labkittest.setup();

            testCase.verifyEqual(location.Owner, "labkit/dta");
            testCase.verifyEqual(location.Contract, "source");
            testCase.verifyEqual(location.Environment, "headless");
            testCase.verifyEqual(location.Folder, string(fullfile(root, ...
                "tests", "specs", "labkit", "dta")));
            testCase.verifyEqual(mark10.Owner, "labkit/mark10");
            testCase.verifyEqual(mark10.Contract, "source");
            testCase.verifyEqual(mark10.Environment, "headless");
            testCase.verifyEqual(mark10.Folder, string(fullfile(root, ...
                "tests", "specs", "labkit", "mark10")));
            testCase.verifyEqual(nidmm.Owner, "labkit/nidmm");
            testCase.verifyEqual(nidmm.Contract, "source");
            testCase.verifyEqual(nidmm.Environment, "headless");
            testCase.verifyEqual(nidmm.Folder, string(fullfile(root, ...
                "tests", "specs", "labkit", "nidmm")));
        end

        function installedLauncherUsesItsFocusedSystemOwner(testCase)
            source = "+labkit/+app/+internal/+launcher/dispatch.m";
            root = labkittest.setup();
            classification = labkittest.classifyPath(source);
            location = labkittest.locate(source);

            testCase.verifyEqual(classification.Role, "installed-launcher");
            testCase.verifyEqual(classification.Owner, ...
                "labkit/app/internal/launcher");
            testCase.verifyEqual(location.Owner, ...
                "labkit/app/internal/launcher");
            testCase.verifyEqual(location.Contract, "system");
            testCase.verifyEqual(location.Environment, "headless");
            testCase.verifyEqual(string(location.Folder), ...
                string(fullfile(root, "tests", "specs", "labkit", ...
                "app", "internal", "launcher")));
        end

        function versionManagementToolUsesItsFocusedSystemOwner(testCase)
            source = "tools/deployment/manageLabKitVersions.m";
            root = labkittest.setup();
            classification = labkittest.classifyPath(source);
            location = labkittest.locate(source);

            testCase.verifyEqual(classification.Role, "deployment-tool");
            testCase.verifyEqual(classification.Owner, "tools/deployment");
            testCase.verifyEqual(location.Owner, "tools/deployment");
            testCase.verifyEqual(location.Contract, "system");
            testCase.verifyEqual(location.Environment, "headless");
            testCase.verifyEqual(string(location.Folder), ...
                string(fullfile(root, "tests", "specs", "tools", "deployment")));
            package = labkittest.classifyPath("tools/deployment/packageLabKitApp.m");
            testCase.verifyEqual(package.Kind, "mapped");
            testCase.verifyEqual(package.Owner, "tools/deployment");
        end

        function codecheckToolUsesItsFocusedSystemOwner(testCase)
            source = "tools/codecheck/runCodecheckReport.m";
            root = labkittest.setup();
            classification = labkittest.classifyPath(source);
            location = labkittest.locate(source);

            testCase.verifyEqual(classification.Role, "codecheck-tool");
            testCase.verifyEqual(classification.Owner, "tools/codecheck");
            testCase.verifyEqual(location.Owner, "tools/codecheck");
            testCase.verifyEqual(location.Contract, "system");
            testCase.verifyEqual(location.Environment, "headless");
            testCase.verifyEqual(string(location.Folder), ...
                string(fullfile(root, "tests", "specs", "tools", "codecheck")));
        end

        function profilingToolUsesItsFocusedSystemOwner(testCase)
            source = "tools/profiling/profileLabKitTarget.m";
            root = labkittest.setup();
            classification = labkittest.classifyPath(source);
            location = labkittest.locate(source);

            testCase.verifyEqual(classification.Role, "profiling-tool");
            testCase.verifyEqual(classification.Owner, "tools/profiling");
            testCase.verifyEqual(location.Owner, "tools/profiling");
            testCase.verifyEqual(location.Contract, "system");
            testCase.verifyEqual(location.Environment, "headless");
            testCase.verifyEqual(string(location.Folder), ...
                string(fullfile(root, "tests", "specs", "tools", "profiling")));
        end

        function locateNormalizesWindowsStyleRepositoryPaths(testCase)
            location = labkittest.locate( ...
                "apps\electrochem\cic\+cic\+analysisRun\computeCIC.m");

            testCase.verifyEqual(string({location.Contract}), ...
                ["scientific", "result", "presentation", "workflow"]);
        end

        function locateMapsStructuralAppRolesWithoutFileNameHeuristics(testCase)
            analysis = labkittest.locate( ...
                "apps/electrochem/vt_resistance/+vt_resistance/+analysisRun/recomputeItems.m");
            result = labkittest.locate( ...
                "apps/electrochem/vt_resistance/+vt_resistance/+resultFiles/writeResultsCSV.m");
            presentation = labkittest.locate( ...
                "apps/electrochem/vt_resistance/+vt_resistance/+workbench/present.m");
            layout = labkittest.locate( ...
                "apps/electrochem/vt_resistance/+vt_resistance/+workbench/buildLayout.m");
            initialState = labkittest.locate( ...
                "apps/electrochem/vt_resistance/+vt_resistance/initialData.m");
            session = labkittest.locate( ...
                "apps/electrochem/vt_resistance/+vt_resistance/createSession.m");

            testCase.verifyEqual(string({analysis.Contract}), ...
                ["scientific", "result", "presentation", "workflow"]);
            testCase.verifyEqual([result.Owner, result.Contract], ...
                ["apps/electrochem/vt_resistance/resultFiles", "result"]);
            testCase.verifyEqual(string({presentation.Owner}), ...
                repmat("apps/electrochem/vt_resistance/workbench", 1, 2));
            testCase.verifyEqual(string({presentation.Contract}), ...
                ["presentation", "workflow"]);
            testCase.verifyEqual(string({layout.Contract}), ...
                ["presentation", "workflow", "product"]);
            testCase.verifyEqual(string({layout.Environment}), ...
                ["", "hidden-gui", "hidden-gui"]);
            testCase.verifyEqual(string({initialState.Contract}), ...
                ["definition", "product", "product"]);
            testCase.verifyEqual([session.Owner, session.Contract], ...
                ["apps/electrochem/vt_resistance", ""]);
        end

        function locateKeepsSemanticHelpersInTheirPhysicalOwner(testCase)
            preview = labkittest.locate( ...
                "apps/gait/gait_analysis/+gait_analysis/+stepPreview/select.m");
            scientific = labkittest.locate( ...
                "apps/image_measurement/video_marker/+video_marker/" + ...
                "+motionEstimate/trackPoints.m");
            source = labkittest.locate( ...
                "apps/statistics/ttest_wizard/+ttest_wizard/" + ...
                "+groupData/selectRows.m");

            testCase.verifyEqual(preview.Owner, ...
                "apps/gait/gait_analysis/stepPreview");
            testCase.verifyEqual(preview.Contract, "presentation");
            testCase.verifyEqual(scientific.Owner, ...
                "apps/image_measurement/video_marker/motionEstimate");
            testCase.verifyEqual(scientific.Contract, "scientific");
            testCase.verifyEqual(source.Owner, ...
                "apps/statistics/ttest_wizard/groupData");
            testCase.verifyEqual(source.Contract, "source");
        end

        function locateMapsCombinedAnalysisCapabilityToOwnedContracts(testCase)
            locations = labkittest.locate( ...
                "apps/force_gauges/mark10_monitor/+mark10_monitor/" + ...
                "+analysis/compute.m");

            testCase.verifyEqual(string({locations.Owner}), ...
                ["apps/force_gauges/mark10_monitor/analysis", ...
                 "apps/force_gauges/mark10_monitor/workbench", ...
                 "apps/force_gauges/mark10_monitor/workbench"]);
            testCase.verifyEqual(string({locations.Contract}), ...
                ["scientific", "presentation", "workflow"]);
            testCase.verifyEqual(string({locations.Environment}), ...
                ["headless", "", "hidden-gui"]);
        end

        function sharedCapabilityPlanUsesExistingBehaviorConsumers(testCase)
            % Real catalog discovery is the oracle: the old folder-name mapping
            % produced nonexistent owners despite executable consumer coverage.
            paths = [ ...
                "apps/electrochem/csc/+csc/+analysisPlot/draw.m", ...
                "apps/electrochem/cic/+cic/createSession.m", ...
                "apps/force_gauges/mark10_monitor/+mark10_monitor/+analysis/present.m", ...
                "apps/force_gauges/mark10_monitor/+mark10_monitor/plotTitle.m", ...
                "apps/image_measurement/batch_crop/+batch_crop/+cropTasks/emptyTask.m", ...
                "apps/image_measurement/batch_crop/+batch_crop/+scaleCalibration/emptyCalibration.m", ...
                "apps/image_measurement/curvature/+curvature/+curveEdit/clear.m", ...
                "apps/image_measurement/flir_thermal/+flir_thermal/+temperatureReadings/changePoint.m", ...
                "apps/image_measurement/image_enhance/+image_enhance/+sourceLibrary/selectPreview.m", ...
                "apps/image_measurement/video_marker/+video_marker/+scaleCalibration/changeReference.m", ...
                "apps/image_measurement/video_marker/+video_marker/+sessionControl/openProject.m", ...
                "apps/image_measurement/video_marker/+video_marker/+skeletonSetup/presets.m"];
            plan = labkittest.plan(Profile="changed", ChangedPaths=paths);
            testCase.verifyNotEmpty(plan.Descriptors);
            testCase.verifyTrue(any(string({plan.Descriptors.Environment}) == "hidden-gui"));
        end

        function appLaunchersUseTheDefinitionEvidenceClosure(testCase)
            locations = labkittest.locate( ...
                "apps/electrochem/cic/labkit_CIC_app.m");

            testCase.verifyEqual(string({locations.Contract}), ...
                ["definition", "product", "product"]);
            testCase.verifyEqual(string({locations.Environment}), ...
                ["headless", "hidden-gui", "path-isolated"]);
            testCase.verifyEqual(string({locations.App}), ["cic", "cic", ""]);
        end

        function layoutChangesRecordOneConcreteManualResponsibility(testCase)
            result = labkittest.plan("File", ...
                "apps/electrochem/vt_resistance/+vt_resistance/+workbench/buildLayout.m");

            testCase.verifyEqual(numel(result.ManualChecks), 1);
            testCase.verifySubstring(result.ManualChecks, "Open vt_resistance");
            testCase.verifySubstring(result.ManualChecks, "pointer interaction");
        end

        function workbenchChangesSelectEveryDeclaredPresentationEnvironment(testCase)
            result = labkittest.plan("File", ...
                "apps/image_measurement/image_match/+image_match/+workbench/buildLayout.m");

            imageMatch = contains(string({result.Descriptors.Id}), "ImageMatch");
            testCase.verifyEqual(string({result.Descriptors(imageMatch).Environment}), ...
                ["headless", "headless", "hidden-gui"]);
        end

        function lowerLevelChangesDoNotAcquireGenericManualChecks(testCase)
            result = labkittest.plan("File", ...
                "apps/electrochem/cic/+cic/+analysisRun/computeCIC.m");

            testCase.verifyEmpty(result.ManualChecks);
        end

        function createSpecWritesTheRequiredMetadataAndFailingPlaceholder(testCase)
            fixture = testCase.applyFixture( ...
                matlab.unittest.fixtures.TemporaryFolderFixture);
            specsRoot = fullfile(fixture.Folder, "specs");
            mkdir(specsRoot);

            file = labkittest.createSpec( ...
                "apps/electrochem/cic/+cic/+analysisRun/computeCIC.m", ...
                "Contract", "scientific", "Name", "PulseWindow", ...
                "Reason", "Regression LK-0001: pulse window must remain bounded.", ...
                "SpecsRoot", specsRoot);
            source = string(fileread(file));

            testCase.verifyEqual(file, string(fullfile(specsRoot, "apps", ...
                "electrochem", "cic", "analysisRun", "PulseWindowSpec.m")));
            testCase.verifySubstring(source, "Contract:scientific");
            testCase.verifySubstring(source, "Env:headless");
            testCase.verifySubstring(source, "Regression LK-0001");
            testCase.verifySubstring(source, "LabKit:TestSpec:Unimplemented");
        end

        function createSpecInfersTheOnlyContractAndRejectsRealAmbiguity(testCase)
            fixture = testCase.applyFixture( ...
                matlab.unittest.fixtures.TemporaryFolderFixture);
            specsRoot = fullfile(fixture.Folder, "specs");
            mkdir(specsRoot);

            file = labkittest.createSpec( ...
                "apps/electrochem/vt_resistance/+vt_resistance/+resultFiles/writeResultsCSV.m", ...
                "Name", "CsvSchema", ...
                "Reason", "Compatibility: CSV columns are a public export contract.", ...
                "SpecsRoot", specsRoot);

            testCase.verifySubstring(string(fileread(file)), "Contract:result");
            testCase.verifyError(@() labkittest.createSpec( ...
                "apps/electrochem/vt_resistance/+vt_resistance/+analysisRun/recomputeItems.m", ...
                "Name", "ResistancePolicy", ...
                "Reason", "Invariant: recomputation preserves item ownership.", ...
                "SpecsRoot", specsRoot), ...
                "LabKit:TestAuthoring:AmbiguousContract");
        end

        function createSpecRequiresOneDurableReasonCategory(testCase)
            fixture = testCase.applyFixture( ...
                matlab.unittest.fixtures.TemporaryFolderFixture);
            specsRoot = fullfile(fixture.Folder, "specs");
            mkdir(specsRoot);

            testCase.verifyError(@() labkittest.createSpec( ...
                "apps/electrochem/cic/+cic/+analysisRun/computeCIC.m", ...
                "Contract", "scientific", "Name", "MissingReason", ...
                "SpecsRoot", specsRoot), "LabKit:TestAuthoring:InvalidReason");
        end

        function calculationFileRejectsMissingContractEvidence(testCase)
            specsRoot = testCase.createCapabilityFixture(false);

            testCase.verifyError(@() labkittest.plan( ...
                "File", "apps/electrochem/cic/+cic/+analysisRun/computeCIC.m", ...
                "SpecsRoot", specsRoot), "LabKit:TestPlan:MissingContract");
        end

        function changedProfileCombinesSemanticClosuresWithoutDuplicates(testCase)
            specsRoot = testCase.createCapabilityFixture(true);
            repositoryOwner = fullfile(specsRoot, "repository");
            mkdir(repositoryOwner);
            testCase.writeSpec(repositoryOwner, "RepositoryPolicySpec", "system");

            changedPathsExpression = ...
                "[""apps/electrochem/cic/+cic/+analysisRun/computeCIC.m""," + ...
                """.gitignore""]";
            output = evalc( ...
                "result = labkittest.plan('Profile', 'changed', " + ...
                "'ChangedPaths', " + changedPathsExpression + ...
                ", 'SpecsRoot', specsRoot);");

            testCase.verifyEqual(string({result.Descriptors.Contracts}), ...
                ["scientific", "result", "presentation", "workflow", "system"]);
            testCase.verifyEqual(numel(unique(string({result.Descriptors.Id}))), 5);
            testCase.verifyEqual(count(string(output), ...
                "LabKit changed plan:"), 1, output);
            testCase.verifySubstring(output, "paths=2");
            testCase.verifySubstring(output, "evidence-owners=4");
            testCase.verifySubstring(output, "contract-queries=5");
            testCase.verifySubstring(output, "unique-tests=5");
            testCase.verifyFalse(contains(output, "0/"));
        end

        function governanceTextLeavesMatlabEvidenceWithExecutableOwners(testCase)
            textPaths = ["AGENTS.md", "+labkit/AGENTS.md", "docs/AGENTS.override.md", ...
                ".agents/migration_guide.md", ".agents/skills/behavior-evals.json", ...
                ".agents/skills/labkit-test-planner/SKILL.md"];
            textPlan = labkittest.plan(Profile="changed", ChangedPaths=textPaths);
            testCase.verifyEmpty(textPlan.Descriptors);
            testCase.verifyEqual([textPlan.Classifications.Role], ...
                repmat("agent-governance", 1, numel(textPaths)));

            mixed = labkittest.plan(Profile="changed", ChangedPaths=[textPaths, ...
                ".agents/skills/example/scripts/probe.m"]);
            testCase.verifyNotEmpty(mixed.Descriptors);
            testCase.verifyEqual(unique([mixed.Descriptors.Owner]), "tests/labkittest");
            testCase.verifyEqual(mixed.Classifications(end).Role, "validation-framework");
        end

        function unknownChangedPathFailsPlanningInsteadOfWidening(testCase)
            specsRoot = testCase.createEnvironmentFixture();

            testCase.verifyError(@() labkittest.plan("Profile", "changed", ...
                "ChangedPaths", "unmapped-policy.txt", "SpecsRoot", specsRoot), ...
                "LabKit:TestPlan:UnknownOwnership");
        end

        function gitAttributesHaveRepositoryPolicyOwnership(testCase)
            result = labkittest.plan(Profile="changed", ChangedPaths=".gitattributes");
            testCase.verifyEqual(result.Classifications.Role, "repository-policy");
            testCase.verifyEqual(unique([result.Descriptors.Owner]), "repository");
        end

        function pythonPackagingPathsBelongToPythonCI(testCase)
            paths = ["launcher.py", "launch.sh", "launch.command", "launch.ps1", ...
                "tools/python-packaging/README.md", ...
                "tools/python-packaging/matlab_subset.py", ...
                "tools/python-packaging/coverage/ecgPreparationReference.m"];
            result = labkittest.plan(Profile="changed", ChangedPaths=paths);
            testCase.verifyEmpty(result.Descriptors);
            testCase.verifyEqual(string({result.Classifications.Kind}), ...
                repmat("ignored", 1, numel(paths)));
            testCase.verifyEqual(string({result.Classifications.Role}), ...
                repmat("python-packaging", 1, numel(paths)));
        end

        function ignoredDocumentationPathDoesNotInventAutomatedEvidence(testCase)
            result = labkittest.plan("Profile", "changed", ...
                "ChangedPaths", "docs/develop/testing.md");

            testCase.verifyEqual(result.Scope, "focused-local");
            testCase.verifyEmpty(result.Descriptors);
            testCase.verifyEqual(result.Classifications.Kind, "ignored");
            testCase.verifySubstring(result.Classifications.Reason, "docsCheck");
        end

        function executorWritesPassingArtifactsForAnIgnoredOnlyPlan(testCase)
            fixture = testCase.applyFixture( ...
                matlab.unittest.fixtures.TemporaryFolderFixture);

            result = labkittest.run("Profile", "changed", ...
                "ChangedPaths", "docs/develop/testing.md", ...
                "ArtifactsRoot", fixture.Folder, "RunName", "ignored-only");

            testCase.verifyEmpty(result.Results);
            summary = jsondecode(fileread(fullfile( ...
                result.Artifacts.Folder, "summary.json")));
            testCase.verifyEqual(summary.tests, 0);
            testCase.verifyEqual(summary.failed, 0);
            testCase.verifyEqual(summary.incomplete, 0);
            testCase.verifyTrue(summary.passed);
        end

        function rootReadmeUsesDocumentationValidationOwnership(testCase)
            result = labkittest.plan("Profile", "changed", ...
                "ChangedPaths", "README.md");

            testCase.verifyEqual(result.Scope, "focused-local");
            testCase.verifyEmpty(result.Descriptors);
            testCase.verifyEqual(result.Classifications.Kind, "ignored");
            testCase.verifyEqual(result.Classifications.Role, "documentation");
            testCase.verifySubstring(result.Classifications.Reason, "docsCheck");
        end

        function validationFrameworkChangeUsesBoundedSystemEvidence(testCase)
            result = labkittest.plan("Profile", "changed", ...
                "ChangedPaths", "tests/+labkittest/plan.m");

            testCase.verifyEqual(result.Scope, "focused-local");
            testCase.verifyEqual(string({result.Descriptors.Owner}), ...
                repmat("tests/labkittest", 1, numel(result.Descriptors)));
        end

        function releaseAssetIntegrityUsesDigestAndByteCount(testCase)
            root = labkittest.setup();
            workflow = string(fileread(fullfile( ...
                root, ".github", "workflows", "release.yml")));
            notes = string(fileread(fullfile( ...
                root, ".github", "RELEASE_NOTES_TEMPLATE.md")));

            testCase.verifySubstring(workflow, ...
                'cmp labkit_launcher.m "artifacts/release/${RELEASE_TAG}/labkit_launcher.m"');
            testCase.verifySubstring(workflow, ...
                'build_python_launcher_asset.sh "$RELEASE_TAG"');
            testCase.verifySubstring(workflow, ...
                "Remote asset digest or byte count does not match:");
            testCase.verifySubstring(workflow, ...
                "[.digest, .size] | @tsv");
            testCase.verifySubstring(workflow, ...
                'for asset in "${assets[@]}"');
            testCase.verifyFalse(contains(workflow, ...
                "gh release verify-asset"));
            testCase.verifySubstring(workflow, ...
                '--title "V${RELEASE_TAG#v}"');
            testCase.verifySubstring(workflow, ...
                "--notes-file .github/RELEASE_NOTES_TEMPLATE.md");
            testCase.verifyFalse(contains(workflow, "--generate-notes"));
            testCase.verifyFalse(contains(workflow, ...
                '--title "LabKit MATLAB Workbench'));
            testCase.verifySubstring(notes, "## Highlights");
            testCase.verifySubstring(notes, "## Upgrade Note");
            testCase.verifySubstring(notes, "## Validation");
        end

        function explainChangedReportsClassificationAndExactEvidence(testCase)
            output = evalc("labkittest.explainChanged(""ChangedPaths"", ""tests/+labkittest/plan.m"");");

            testCase.verifySubstring(string(output), "classification: mapped");
            testCase.verifySubstring(string(output), ...
                "tests/labkittest / system / headless");
        end

        function appsProfileIncludesGuiAndResetPathEvidence(testCase)
            result = labkittest.plan("Profile", "apps");

            testCase.verifyEqual(string({result.Groups.Environment}), ...
                ["hidden-gui", "path-isolated"]);
            environments = string({result.Descriptors.Environment});
            testCase.verifyGreaterThanOrEqual(sum(environments == "hidden-gui"), ...
                numel(fieldnames(labkittest.publicApps())));
            isolated = result.Descriptors(environments == "path-isolated");
            testCase.verifyNumElements(isolated, 1);
            testCase.verifySubstring(isolated.Id, ...
                "AppIsolationConformanceSpec/");
        end

        function appsProfileRunsBothEnvironmentGroupsInOneArtifact(testCase)
            specsRoot = testCase.createEnvironmentFixture();
            fixture = testCase.applyFixture( ...
                matlab.unittest.fixtures.TemporaryFolderFixture);

            result = labkittest.run("Profile", "apps", ...
                "SpecsRoot", specsRoot, "ArtifactsRoot", fixture.Folder, ...
                "RunName", "apps");

            testCase.verifyEqual(string({result.Plan.Groups.Environment}), ...
                ["hidden-gui", "path-isolated"]);
            testCase.verifyNumElements(result.Results, 2);
            testCase.verifyTrue(all(cellfun(@(group) ...
                all([group.Passed]), result.Results)));
            testCase.verifyEqual(exist(fullfile( ...
                result.Artifacts.Folder, "junit.xml"), "file"), 2);
        end

        function changedProfileIncludesTrackedAndUntrackedPreCommitPaths(testCase)
            [repository, specsRoot] = testCase.createGitRepository();
            testCase.writeTextFile(fullfile(repository, "docs", "tracked-source.md"), "changed");
            testCase.writeTextFile(fullfile(repository, "site", "untracked-source.md"), "new");

            result = labkittest.plan("Profile", "changed", ...
                "RepositoryRoot", repository, "SpecsRoot", specsRoot);

            testCase.verifyEqual(string({result.Classifications.Kind}), ["ignored", "ignored"]);
            testCase.verifyTrue(any(contains(string({result.Classifications.Path}), ...
                "tracked-source.md")));
            testCase.verifyTrue(any(contains(string({result.Classifications.Path}), ...
                "untracked-source.md")));
        end

        function changedProfileClassifiesDeletedSourcePaths(testCase)
            [repository, specsRoot] = testCase.createGitRepository();
            deleted = fullfile(repository, "docs", "deleted-source.md");
            retained = fullfile(repository, "docs", "retained-source.md");
            testCase.writeTextFile(deleted, "delete me");
            testCase.writeTextFile(retained, "baseline");
            testCase.runGit(repository, "add docs");
            testCase.runGit(repository, "commit -m docs");
            delete(deleted);
            testCase.writeTextFile(retained, "changed");

            result = labkittest.plan("Profile", "changed", ...
                "RepositoryRoot", repository, "SpecsRoot", specsRoot);

            testCase.verifyEqual(sort(string({result.Classifications.Path})), ...
                ["docs/deleted-source.md", "docs/retained-source.md"]);
        end

        function changedProfileIncludesCompleteTaskBranchAndWorkingTree(testCase)
            % Oracle: the known task delta, independent of planner selection.
            % Counterfactual: HEAD-only or last-commit selection loses first.md.
            [repository, specsRoot] = testCase.createGitRepository();
            testCase.runGit(repository, "update-ref refs/remotes/origin/main HEAD");
            testCase.writeTextFile(fullfile(repository, "docs", "first.md"), "first");
            testCase.runGit(repository, "add docs");
            testCase.runGit(repository, "commit -m first");
            testCase.writeTextFile(fullfile(repository, "docs", "second.md"), "second");
            testCase.runGit(repository, "add docs");
            testCase.runGit(repository, "commit -m second");

            clean = labkittest.plan("Profile", "changed", ...
                "RepositoryRoot", repository, "SpecsRoot", specsRoot);
            testCase.verifyEqual(sort(string({clean.Classifications.Path})), ...
                ["docs/first.md", "docs/second.md"]);

            testCase.writeTextFile(fullfile(repository, "docs", "second.md"), "edited");
            testCase.writeTextFile(fullfile(repository, "docs", "third.md"), "untracked");
            dirty = labkittest.plan("Profile", "changed", ...
                "RepositoryRoot", repository, "SpecsRoot", specsRoot);
            testCase.verifyEqual(sort(string({dirty.Classifications.Path})), ...
                ["docs/first.md", "docs/second.md", "docs/third.md"]);
        end

        function changedProfileClassifiesBothSidesOfRename(testCase)
            % A moved source has both an old ownership boundary and a new one.
            [repository, specsRoot] = testCase.createGitRepository();
            testCase.writeTextFile(fullfile(repository, "docs", "before.md"), "same");
            testCase.runGit(repository, "add docs");
            testCase.runGit(repository, "commit -m source");
            testCase.runGit(repository, "mv docs/before.md docs/after.md");

            result = labkittest.plan("Profile", "changed", ...
                "RepositoryRoot", repository, "SpecsRoot", specsRoot);
            testCase.verifyEqual(sort(string({result.Classifications.Path})), ...
                ["docs/after.md", "docs/before.md"]);
        end

        function changedProfileRejectsUnownedDeletion(testCase)
            % Deletion cannot silently turn unclassified source into passing docs evidence.
            [repository, specsRoot] = testCase.createGitRepository();
            delete(fullfile(repository, "baseline.m"));
            testCase.writeTextFile(fullfile(repository, "docs", "changed.md"), "changed");

            testCase.verifyError(@() labkittest.plan("Profile", "changed", ...
                "RepositoryRoot", repository, "SpecsRoot", specsRoot), ...
                "LabKit:TestPlan:UnknownOwnership");
        end

        function changedProfileUsesJustCommittedPathsAfterCleanCheckpoint(testCase)
            [repository, specsRoot] = testCase.createGitRepository();
            testCase.writeTextFile(fullfile(repository, "docs", "checkpoint-source.md"), "changed");
            testCase.runGit(repository, "add docs/checkpoint-source.md");
            testCase.runGit(repository, "commit -m checkpoint");

            result = labkittest.plan("Profile", "changed", ...
                "RepositoryRoot", repository, "SpecsRoot", specsRoot);

            testCase.verifyEqual(result.Classifications.Kind, "ignored");
            testCase.verifySubstring(result.Classifications.Path, "checkpoint-source.md");
        end

        function catalogPreservesEveryParameterizedIdentity(testCase)
            % Oracle: two declared values produce two distinct runnable identities.
            % Dropping parameter suffixes or collapsing methods loses a case.
            specsRoot = testCase.createFixtureTree([ ...
                "classdef ProbeSpec < matlab.unittest.TestCase", ...
                "    properties (TestParameter)", ...
                "        Input = struct('first', 1, 'second', 2)", ...
                "    end", ...
                "    methods (Test, TestTags = {'Contract:system', 'Env:headless'})", ...
                "        function proof(testCase, Input), testCase.verifyGreaterThan(Input, 0), end", ...
                "    end", ...
                "end"]);

            descriptors = labkittest.catalog("Owner", "system/probe", ...
                "SpecsRoot", specsRoot);

            testCase.verifyEqual(sort(string({descriptors.Id})), ...
                ["ProbeSpec/proof(Input=first)", "ProbeSpec/proof(Input=second)"]);
            tests = [descriptors.Test];
            testCase.verifyEqual(string({tests.Name}), ...
                string({descriptors.Id}));
        end

        function facadeChangeSelectsDeclaringAppConsumers(testCase)
            % A direct-facade-only planner would omit ECG's requirement and
            % workflow. An App-wide fallback would also run unrelated EIS tests.
            plan = labkittest.plan(File="+labkit/+biosignal/readRecording.m");
            ids = string({plan.Descriptors.Id});
            owners = string({plan.Descriptors.Owner});

            testCase.verifyTrue(any(owners == "labkit/biosignal"));
            testCase.verifyTrue(any(contains(ids, "(App=ecg_print)")));
            testCase.verifyTrue(any(owners == "apps/wearable/ecg_print/workbench" & ...
                string({plan.Descriptors.Contracts}) == "workflow"));
            testCase.verifyFalse(any(startsWith(owners, "apps/electrochem/")));
        end

        function definitionFileSelectsItsCompleteConformanceEvidence(testCase)
            % Oracle: MATLAB discovers the conformance cases independently.
            % Omitting a case or selecting another App violates this closure.
            root = labkittest.setup();
            suite = matlab.unittest.TestSuite.fromFolder(fullfile( ...
                root, "tests", "specs", "apps", "conformance"));
            appCases = suite(contains(string({suite.Name}), "(App=cic)"));
            isolation = suite(arrayfun(@(test) ...
                any(string(test.Tags) == "Env:path-isolated"), suite));
            expected = [appCases, isolation];

            result = labkittest.plan( ...
                "File", "apps/electrochem/cic/+cic/definition.m");

            testCase.assertNotEmpty(appCases);
            testCase.assertNotEmpty(isolation);
            testCase.verifyEqual(sort(string({result.Descriptors.Id})), ...
                sort(string({expected.Name})));
            testCase.verifyEqual(unique(string({result.Descriptors.Environment})), ...
                ["headless", "hidden-gui", "path-isolated"]);
        end

        function isolatedProbeReportsLaterAppsAfterAnEarlierFailure(testCase)
            apps = labkittest.publicApps();
            valid = apps.cic;
            invalid = valid;
            invalid.Package = "missing_app";
            previousPath = path;
            previousFolder = pwd;

            [status, output] = labkittest.runIsolatedAppProbes([invalid, valid]);

            testCase.verifyNotEqual(status, 0);
            testCase.verifySubstring(string(output), ...
                "ISOLATED_APP_PROBE missing_app FAIL");
            testCase.verifySubstring(string(output), "ISOLATED_APP_PROBE cic PASS");
            testCase.verifyEqual(path, previousPath);
            testCase.verifyEqual(pwd, previousFolder);
        end

        function isolatedProbeDoesNotResolveASiblingAppsLoadedFunction(testCase)
            fixture = testCase.applyFixture( ...
                matlab.unittest.fixtures.TemporaryFolderFixture);
            token = string(randi(10^9));
            first = "isolatedfirst" + token;
            second = "isolatedsecond" + token;
            firstFolder = testCase.writeIsolatedFixtureApp( ...
                fixture.Folder, first, "");
            secondFolder = testCase.writeIsolatedFixtureApp( ...
                fixture.Folder, second, first);
            apps = struct( ...
                "Package", {first, second}, ...
                "Folder", {string(firstFolder), string(secondFolder)});

            [status, output] = labkittest.runIsolatedAppProbes(apps);

            testCase.verifyNotEqual(status, 0);
            testCase.verifySubstring(string(output), ...
                "ISOLATED_APP_PROBE " + first + " PASS");
            testCase.verifySubstring(string(output), ...
                "ISOLATED_APP_PROBE " + second + " FAIL");
        end
    end

    methods (Access = private)
        function specsRoot = createFixtureTree(testCase, lines)
            fixture = testCase.applyFixture( ...
                matlab.unittest.fixtures.TemporaryFolderFixture);
            specsRoot = fullfile(fixture.Folder, "specs");
            owner = fullfile(specsRoot, "system", "probe");
            mkdir(owner);
            file = fullfile(owner, "ProbeSpec.m");
            fid = fopen(file, "w");
            cleanup = onCleanup(@() fclose(fid));
            fprintf(fid, "%s\n", strjoin(lines, newline));
            clear cleanup
        end

        function [repository, specsRoot] = createGitRepository(testCase)
            fixture = testCase.applyFixture( ...
                matlab.unittest.fixtures.TemporaryFolderFixture);
            repository = string(fixture.Folder);
            specsRoot = fullfile(repository, "specs");
            owner = fullfile(specsRoot, "system", "probe");
            guiOwner = fullfile(specsRoot, "system", "gui");
            isolatedOwner = fullfile(specsRoot, "system", "isolated");
            mkdir(owner);
            mkdir(guiOwner);
            mkdir(isolatedOwner);
            testCase.writeSpec(owner, "ProbeSpec", "system");
            testCase.writeSpec(guiOwner, "GuiSpec", "system", "hidden-gui");
            testCase.writeSpec(isolatedOwner, "IsolatedSpec", "system", ...
                "path-isolated");
            testCase.writeTextFile(fullfile(repository, "baseline.m"), "baseline");
            testCase.runGit(repository, "init");
            testCase.runGit(repository, "config user.email labkit-test@example.invalid");
            testCase.runGit(repository, "config user.name LabKitTest");
            testCase.runGit(repository, "add baseline.m specs");
            testCase.runGit(repository, "commit -m baseline");
        end

        function runGit(testCase, repository, gitArguments)
            % Secondary-runtime test boundary: synthetic Git state drives selection.
            [status, output] = system(char("git -C " + ...
                testCase.shellQuote(repository) + " " + gitArguments));
            testCase.assertEqual(status, 0, string(output));
        end

        function writeTextFile(~, file, contents)
            folder = fileparts(file);
            if exist(folder, "dir") ~= 7
                mkdir(folder);
            end
            fid = fopen(file, "w");
            cleanup = onCleanup(@() fclose(fid));
            fprintf(fid, "%s\n", contents);
            clear cleanup
        end

        function value = shellQuote(~, value)
            quote = string(char(34));
            value = quote + replace(string(value), quote, "\\" + quote) + quote;
        end

        function specsRoot = createCapabilityFixture(testCase, includePresentation)
            fixture = testCase.applyFixture( ...
                matlab.unittest.fixtures.TemporaryFolderFixture);
            specsRoot = fullfile(fixture.Folder, "specs");
            owner = fullfile(specsRoot, "apps", "electrochem", "cic", ...
                "analysisRun");
            mkdir(owner);
            testCase.writeSpec(owner, "ScientificSpec", "scientific");
            resultOwner = fullfile(specsRoot, "apps", "electrochem", "cic", ...
                "resultFiles");
            mkdir(resultOwner);
            testCase.writeSpec(resultOwner, "ResultSpec", "result");
            if includePresentation
                presentationOwner = fullfile(specsRoot, "apps", "electrochem", ...
                    "cic", "workbench");
                mkdir(presentationOwner);
                testCase.writeSpec(presentationOwner, "PresentationSpec", "presentation");
                testCase.writeSpec(presentationOwner, "WorkflowSpec", "workflow", ...
                    "hidden-gui");
            end
        end

        function specsRoot = createEnvironmentFixture(testCase)
            specsRoot = testCase.createCapabilityFixture(true);
            guiOwner = fullfile(specsRoot, "system", "gui");
            isolatedOwner = fullfile(specsRoot, "system", "isolated");
            mkdir(guiOwner);
            mkdir(isolatedOwner);
            testCase.writeSpec(guiOwner, "GuiSpec", "system", "hidden-gui");
            testCase.writeSpec(isolatedOwner, "IsolatedSpec", "system", ...
                "path-isolated");
        end

        function writeSpec(~, owner, className, contract, environment)
            if nargin < 5
                environment = "headless";
            end
            file = fullfile(owner, className + ".m");
            source = strjoin([ ...
                "classdef " + className + " < matlab.unittest.TestCase", ...
                "    methods (Test, TestTags = {'Contract:" + contract + ...
                    "', 'Env:" + environment + "'})", ...
                "        function proof(testCase), testCase.verifyTrue(true), end", ...
                "    end", ...
                "end"], newline);
            fid = fopen(file, "w");
            cleanup = onCleanup(@() fclose(fid));
            fprintf(fid, "%s\n", source);
            clear cleanup
        end

        function folder = writeIsolatedFixtureApp(testCase, root, package, sibling)
            folder = fullfile(root, package);
            packageFolder = fullfile(folder, "+" + package);
            mkdir(packageFolder);
            dependency = [ ...
                "function onlyFromFirst()", ...
                "end"];
            testCase.writeTextFile(fullfile(packageFolder, "onlyFromFirst.m"), ...
                strjoin(dependency, newline));
            prefix = strings(1, 0);
            if strlength(sibling) > 0
                prefix = sibling + ".onlyFromFirst();";
            end
            definition = [ ...
                "function app = definition()", ...
                prefix, ...
                "app = labkit.app.Definition( ...", ...
                "    Entrypoint=""labkit_" + package + "_app"", ...", ...
                "    AppId=""" + package + """, Title=""" + package + """, ...", ...
                "    Family=""Tests"", AppVersion=""1.0.0"", Updated=""2026-07-25"", ...", ...
                "    Requirements=labkit.contract.requirements(), ...", ...
                "    Workbench=labkit.app.layout.workbench({}), ...", ...
                "    CreateState=@createState);", ...
                "end", ...
                "function state = createState(~, ~)", ...
                "state = struct();", ...
                "end"];
            testCase.writeTextFile(fullfile(packageFolder, "definition.m"), ...
                strjoin(definition, newline));
        end
    end
end
