classdef RamanWorkflowSpec < matlab.unittest.TestCase
    methods (Test, TestTags = {'Contract:workflow', 'Env:hidden-gui'})
        function comparesAndExports(testCase)
            folder = testCase.applyFixture(matlab.unittest.fixtures.TemporaryFolderFixture).Folder;
            file = fullfile(folder,"series.csv");
            output = fullfile(folder,"results.csv");
            x = (400:0.5:1750)';
            background = 50+0.00003*(x-1200).^2+0.35*sin(2*x);
            peak = @(center,width) exp(-0.5*((x-center)/width).^2);
            a = background+30*peak(810,13)+11*peak(1120,18)+55*peak(1440,12);
            b = background+18*peak(810,13)+22*peak(1120,18)+38*peak(1450,12);
            writetable(table(x,a,b,VariableNames=["Shift","Before","After"]),file);
            backend = struct("chooseOutputFile",@(~,~) labkit.app.dialog.Choice(output), ...
                "alert",@(~,~) []);
            definition = raman.definition();
            journal = labkittest.temporarySessionJournal(definition,folder);
            runtime = labkittest.createMatlabRuntime(definition,[],backend,journal);
            cleanup = onCleanup(@() runtime.close());
            runtime.applyFileSelection("files",file,1);
            runtime.invokeAction("analyze");
            items = runtime.State.session.result;
            testCase.assertNumElements(items,2);
            runtime.applyControlValue("focus",items(2).name);
            runtime.applyControlValue("reference",items(1).name);
            runtime.applyControlValue("display","Normalized");
            fig = runtime.figureHandle();
            testCase.verifyEqual(string(fig.Visible),"off");
            ax = findall(fig,"Tag","spectra.processed");
            testCase.assertNotEmpty(ax);
            testCase.verifyNumElements(findall(ax,"Type","line"),4);
            labkittest.captureAppPreview(fig,"raman");
            runtime.invokeAction("exportData");
            testCase.verifyEqual(height(readtable(output)),2*numel(x));
            runtime.applyControlValue("window",11);
            testCase.verifyEmpty(findall(ax,"Type","line"));
            runtime.invokeAction("analyze");
            testCase.verifyEqual(runtime.State.session.settings.window,11);
        end
    end
end
