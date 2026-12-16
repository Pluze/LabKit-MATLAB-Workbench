classdef ResponseReviewWorkflowSpec < matlab.unittest.TestCase
    %RESPONSEREVIEWWORKFLOWSPEC Specify metrics review, export, and restore.

    methods (Test, TestTags = {'Contract:workflow', 'Env:hidden-gui'})
        function loadsPreviewsExportsResetsAndRestoresMetrics(testCase)
            folder = testCase.applyFixture( ...
                matlab.unittest.fixtures.TemporaryFolderFixture).Folder;
            segmentPath = fullfile(folder, "segments.csv");
            writeSegments(segmentPath);
            backend = struct( ...
                "alert", @(~, ~) [], ...
                "chooseOutputFolder", @(~) labkit.app.dialog.Choice(folder));
            definition = response_review_stats.definition();
            journal = labkittest.temporarySessionJournal(definition, folder);
            runtime = labkittest.createMatlabRuntime( ...
                definition, [], backend, journal);
            cleanup = onCleanup(@() runtime.close());
            figureValue = runtime.figureHandle();

            runtime.applyFileSelection("inputFile", string(segmentPath), 1);
            runtime.applyControlValue("baselineWindowSec", [0 .003]);
            runtime.applyControlValue("noiseWindowSec", [0 .003]);
            runtime.invokeAction("loadMetrics");
            plotPanel = findall(figureValue, "Tag", "preview");
            preview = findall(plotPanel, "-isa", "matlab.ui.control.UIAxes");
            testCase.assertNumElements(preview, 1);
            testCase.verifyEqual(preview.XTick, [1 2]);
            mode = findall(figureValue, "Tag", "preview.viewMode.2");
            testCase.assertNumElements(mode, 1);
            mode.ButtonPushedFcn(mode, []);
            testCase.verifyEqual(mode.Parent.UserData.Selected,"Aligned");
            drawnow;
            testCase.verifyEqual(string(preview.XTickLabelMode), "auto");
            testCase.verifyEqual(preview.XTickLabelRotation, 0);
            ticksInView = preview.XTick >= preview.XLim(1) & preview.XTick <= preview.XLim(2);
            testCase.verifyGreaterThan(nnz(ticksInView), 1);
            labkittest.captureAppPreview(runtime.figureHandle(), "response-review-stats");
            runtime.invokeAction("chooseOutputFolder");
            runtime.invokeAction("exportMetrics");

            testCase.verifyEqual(height(runtime.State.session.cache.metrics), 2);
            testCase.verifyEqual(height(runtime.State.session.cache.summary), 2);
            testCase.verifyGreaterThan( ...
                runtime.State.session.cache.plotViewRevision, 0);
            testCase.verifyEqual(runtime.State.session.view.previewMode, "Aligned");
            testCase.verifyNotEmpty(preview.Children);
            exportedPath = fullfile(folder, "response_review_metrics.csv");
            testCase.verifyTrue(isfile(exportedPath));
            exported = readtable(exportedPath);
            testCase.verifyEqual(height(exported), height(runtime.State.session.cache.metrics));
            testCase.verifyEqual(exported.Properties.VariableNames, ...
                runtime.State.session.cache.metrics.Properties.VariableNames);
            runtime.invokeAction("clearOutputFolder");
            testCase.verifyEqual(runtime.State.session.workflow.outputFolder, "");
            runtime.invokeAction("resetWorkflow");
            testCase.verifyEmpty(runtime.State.session.cache.metrics);
            testCase.verifyTrue(isfile(exportedPath));
            clear cleanup
        end
    end
end

function writeSegments(path)
Time_s = (0:.001:.020).';
Signal1 = zeros(size(Time_s));
Signal2 = zeros(size(Time_s));
Signal1(Time_s == .006) = 2;
Signal1(Time_s == .010) = -1;
Signal2(Time_s == .007) = 3;
Signal2(Time_s == .011) = -2;
writetable(table(Time_s, Signal1, Signal2), path);
end
