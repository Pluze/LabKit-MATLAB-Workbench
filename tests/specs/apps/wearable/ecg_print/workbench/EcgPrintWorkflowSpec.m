classdef EcgPrintWorkflowSpec < matlab.unittest.TestCase
    methods (Test, TestTags={'Contract:workflow','Env:hidden-gui'})
        function opensAcqAndKeepsItsClockAfterRefreshAndChannelChange(testCase)
            testCase.assertEqual(string(getenv('LABKIT_GUI_TEST_MODE')), "hidden");
            folder = testCase.applyFixture(matlab.unittest.fixtures.TemporaryFolderFixture).Folder;
            source = testfixtures.biosignal.writeAcq(folder);
            project = ecg_print.initialData();
            project.parameters.timeUnit = "samples";
            project.parameters.fallbackFs = 111;
            definition = ecg_print.definition();
            journal = labkittest.temporarySessionJournal(definition, folder);
            runtime = labkittest.createMatlabRuntime(definition, project, struct(), journal);
            cleanup = onCleanup(@() runtime.close());
            testCase.assertFalse(runtime.StartupFailed);

            runtime.applyFileSelection("recording", source, 1);
            testCase.verifySubstring(runtime.State.session.workflow.importStatus, "biopac_acq");
            testCase.verifyEqual(runtime.State.session.cache.signal.values, [1.75; -0.75; 0.25]);
            testCase.verifyEqual(runtime.State.session.cache.signal.fs, 2000);
            timeUnit = findall(runtime.figureHandle(), 'Tag', 'timeUnit');
            testCase.verifyEqual(string(timeUnit.Enable), "off");

            runtime.invokeAction("refreshImport");
            runtime.applyControlValue("channel", "Reference");
            testCase.verifyEqual(runtime.State.session.cache.signal.time, [0; 0.0005; 0.001]);
            testCase.verifyEqual(runtime.State.session.cache.signal.fs, 2000);
            testCase.verifyEqual(runtime.State.session.cache.signal.values, [0.25; 0.5; 0.75]);
        end

        function importsAnalyzesReviewsAndExportsOneResult(testCase)
            % Hidden mode must be active before native construction. Exact
            % per-beat exports and diagnostics are the independent outcomes.
            testCase.assertEqual(string(getenv('LABKIT_GUI_TEST_MODE')),"hidden");
            folder=testCase.applyFixture(matlab.unittest.fixtures.TemporaryFolderFixture).Folder;
            project=ecgWorkflowProject(string(folder),70);
            project.parameters.roiEnd=1901; % A previous file must not define the new range.
            statsPath=fullfile(folder,'statistics.csv');
            csvPath=fullfile(folder,'beats.csv');matPath=fullfile(folder,'analysis.mat');
            backend=struct('chooseOutputFile',@(~,name)choose(name,csvPath,matPath,statsPath), ...
                'alert',@(~,~)[]);
            definition=ecg_print.definition();journal=labkittest.temporarySessionJournal(definition,folder);
            runtime=labkittest.createMatlabRuntime(definition,project,backend,journal);
            cleanup=onCleanup(@()runtime.close());
            testCase.assertFalse(runtime.StartupFailed);
            testCase.assertEqual(string(runtime.figureHandle().Visible),"off");
            testCase.verifyEmpty(findall(runtime.figureHandle(),"Tag","recordingSection.heading"));
            testCase.verifyEqual(runtime.State.project.parameters.roiEnd,70,AbsTol=1e-8);
            for id=["roiStart","roiEnd"]
                spinner=findall(runtime.figureHandle(),'Tag',id);
                spinner=spinner(arrayfun(@(v)isprop(v,'Step'),spinner));
                testCase.assertNotEmpty(spinner);testCase.verifyEqual(spinner(1).Step,.1);
            end
            endControl=findall(runtime.figureHandle(),'Tag','roiEnd');
            for c=endControl(:)'
                if isprop(c,'Step'),testCase.verifyEqual(c.Step,.1);end
                if isprop(c,'Limits'),testCase.verifyEqual(c.Limits,[0 70],AbsTol=1e-8);end
            end
            rate = findall(runtime.figureHandle(),'Tag','fallbackFs');
            checkbox = findall(runtime.figureHandle(),'Tag','manualSampleRate');
            testCase.verifyClass(checkbox,'matlab.ui.control.CheckBox');
            testCase.verifyFalse(checkbox.Value);
            testCase.verifyEqual(string(rate.Value),"500");
            testCase.verifyEqual(string(rate.Enable),"off");
            runtime.applyControlValue("manualSampleRate",true);
            testCase.verifyEqual(string(rate.Enable),"on");
            runtime.applyControlValue("fallbackFs","400");
            testCase.verifyTrue(runtime.State.session.importDirty);
            control=findall(runtime.figureHandle(),'Tag','analyze');
            testCase.verifyEqual(string(control.Enable),"off");
            runtime.invokeAction('refreshImport');
            testCase.verifyFalse(runtime.State.session.importDirty);
            testCase.verifyEqual(runtime.State.session.cache.signal.fs,400);
            testCase.verifyEqual(string(rate.Value),"400");
            runtime.applyControlValue("manualSampleRate",false);
            testCase.verifyEqual(string(rate.Enable),"off");
            runtime.invokeAction("refreshImport");
            testCase.verifyEqual(string(rate.Value),"500");
            runtime.applyControlValue('channel',"ECG");
            testCase.verifyEqual(runtime.State.session.cache.signal.fs,500,AbsTol=1e-8);
            testCase.verifyEqual(numel(runtime.State.session.cache.signal.values),35001);
            runtime.invokeAction('analyze');result=runtime.State.session.cache.ecgNext;
            labkittest.captureAppPreview(runtime.figureHandle(), "ecg-print");
            testCase.assertTrue(result.ok,result.status);
            testCase.verifyGreaterThan(nnz(result.perBeat.Status=="complete"),60);
            testCase.verifySubstring(runtime.State.session.analysisStatus,"ECGNExT:");
            % Full-interval views use the applied ROI and preserve the exact
            % extraction coordinates instead of mapping noise onto raw time.
            m=ecg_print.analysisRun.debugModel(runtime.State.session.cache,false);
            testCase.verifyEqual(m.raw.values,result.raw);
            testCase.verifyEqual(m.template.values,[result.synthetic result.bandpassed]);
            testCase.verifyEqual(m.residual.values,result.raw-result.synthetic);
            testCase.verifyEqual(m.noise.time,result.time);
            testCase.verifyEqual(m.noise.values,result.noise);
            metricSamples=~isnan(m.metricNoise.time);
            testCase.verifyEqual(m.metricNoise.values(metricSamples),result.statisticsNoise.detrended);
            testCase.verifyEqual(m.metricNoise.time(metricSamples),result.time);
            testCase.verifyEqual(nnz(~metricSamples),nnz(diff(result.beatIndex)));
            noiseAxis=findall(runtime.figureHandle(),'Tag','resultsAxes.noise');
            ratioAxis=findall(runtime.figureHandle(),'Tag','resultsAxes.ratio');
            noiseLine=findall(noiseAxis,'Type','line');ratioLine=findall(ratioAxis,'Type','line');
            testCase.verifyEqual(noiseLine.YData(:),result.perBeat.NoiseRMS);
            testCase.verifyEqual(ratioLine.YData(:),result.perBeat.QRSNoiseDb);
            testCase.verifyEqual(ratioLine.XData(:),result.perBeat.RTime);
            testCase.verifyEqual(m.limits,[0 (numel(result.raw)-1)/result.fs]);
            ids=["raw","template","residual","noise","metricNoise","beatNoise","beatPeak","beatSnr"];
            for k=1:8
                ax=findall(runtime.figureHandle(),'Tag',"debugAxes."+ids(k));
                testCase.verifyEqual(ax.Layout.Row,k);
                testCase.verifyEqual(ax.XLim,m.limits);
            end
            top=findall(runtime.figureHandle(),'Tag','debugAxes.raw');
            bottom=findall(runtime.figureHandle(),'Tag','debugAxes.noise');
            residual=findall(runtime.figureHandle(),'Tag','debugAxes.residual');
            testCase.verifyEqual(residual.YLim,bottom.YLim);
            template=findall(runtime.figureHandle(),'Tag','debugAxes.template');
            testCase.verifyEmpty(template.Legend);
            finalNoise=findall(runtime.figureHandle(),'Tag','debugAxes.metricNoise');
            plotted=findall(finalNoise,'Type','line');
            testCase.verifyEqual(plotted.YData(:),m.metricNoise.values);
            for pair=["beatNoise","NoiseRMS";"beatPeak","QRSPeakToPeak";"beatSnr","QRSNoiseDb"]'
                metricAxis=findall(runtime.figureHandle(),'Tag',"debugAxes."+pair(1));
                metricLine=findall(metricAxis,'Type','line');
                testCase.verifyEqual(metricLine.YData(:),result.perBeat.(pair(2)));
                testCase.verifyEqual(metricLine.XData(:),result.perBeat.RTime);
            end
            xlim(top,[10 12]);testCase.verifyEqual(bottom.XLim,[10 12]);
            testCase.verifyEqual(metricAxis.XLim,[10 12]);
            runtime.applyControlValue('debugOverlay',true);
            testCase.verifyEqual(top.Layout.Row,[1 5]);
            testCase.verifyEqual(string(bottom.Visible),"off");
            lines=findall(top,'Type','line');testCase.verifyEqual(numel(lines),6);
            runtime.applyControlValue('debugOverlay',false);
            testCase.verifyEqual(top.Layout.Row,1);testCase.verifyEqual(string(bottom.Visible),"on");
            testCase.verifyEqual(top.XLim,bottom.XLim);
            % Repeated redraws retain live linkage, not merely equal limits.
            xlim(top,[14 16]);testCase.verifyEqual(bottom.XLim,[14 16]);
            testCase.verifyEqual(metricAxis.XLim,[14 16]);
            templatePage=findall(runtime.figureHandle(),'Tag','templatesPage');
            testCase.assertNotEmpty(templatePage);
            labkittest.pressPage(runtime.figureHandle(),"templatesPage");
            selector=findall(runtime.figureHandle(),'Tag','templateWindow');
            testCase.verifyClass(selector,'matlab.ui.control.DropDown');
            testCase.verifyNumElements(selector.Items,numel(result.windows));
            testCase.verifySubstring(string(selector.Items{2}),'Window 2 | File ');
            runtime.applyControlValue('templateWindow',string(selector.Items{2}));
            testCase.verifyEqual(runtime.State.session.templateWindow,2);
            morphology=ecg_print.analysisRun.morphologyModel(runtime.State.session.cache,2);
            testCase.verifyEqual(morphology.window,2);
            selectedAxis=findall(runtime.figureHandle(),'Tag','morphologyAxes.selected');
            testCase.verifyEqual(findall(templatePage,'Tag','morphologyAxes.selected'),selectedAxis);
            templateLine=findall(selectedAxis,'Type','line','DisplayName','Final median');
            testCase.verifyEqual(templateLine.YData(:),result.windows(2).template(:));
            testCase.verifyEqual(numel(findall(selectedAxis,'Type','line')),numel(morphology.beatNumbers)+1);
            windowNoise=findall(runtime.figureHandle(),'Tag','morphologyAxes.noise');
            allAxis=findall(runtime.figureHandle(),'Tag','morphologyAxes.all');
            testCase.verifyEqual(selectedAxis.Layout.Row,1);
            testCase.verifyEqual(windowNoise.Layout.Row,2);
            testCase.verifyEqual(allAxis.Layout.Row,3);
            testCase.verifyEqual(selectedAxis.XLim,windowNoise.XLim);
            xlim(selectedAxis,[-.15 .25]);
            testCase.verifyEqual(windowNoise.XLim,[-.15 .25]);
            e=result.windows(2).extraction;
            for k=1:numel(morphology.noiseBeats)
                beat=morphology.noiseBeats(k);
                curve=findall(windowNoise,'Type','line','DisplayName',sprintf('Beat %d',beat.beat));
                testCase.verifyEqual(curve.YData(:),beat.values);
                testCase.verifyEqual(curve.XData(:),beat.time);
                first=result.windows(2).startIndex;last=result.windows(2).endIndex;
                globalBeats=find(result.rPeaks>=first & result.rPeaks<=last);
                local=find(globalBeats==beat.beat);
                mask=result.beatIndex==beat.beat;
                expected=result.time(mask)-(result.rPeaks(beat.beat)-1)/result.fs ...
                    +e.alignment.timeShiftSamples(local)/result.fs;
                testCase.verifyEqual(curve.XData(:),expected(:));
                testCase.verifyEqual(curve.YData(:),result.statisticsNoise.detrended(mask));
                testCase.verifyEqual(sqrt(mean(curve.YData.^2)),result.perBeat.NoiseRMS(beat.beat),AbsTol=1e-12);
                testCase.verifyEqual(beat.sourceWindow,result.perBeat.Window(beat.beat));
            end
            allAxis=findall(runtime.figureHandle(),'Tag','morphologyAxes.all');
            for k=1:numel(result.windows)
                curve=findall(allAxis,'Type','line','DisplayName',sprintf('Window %d',k));
                testCase.verifyEqual(curve.YData(:),result.windows(k).template(:));
            end
            runtime.applyControlValue('templateWindow',string(selector.Items{1}));
            firstModel=ecg_print.analysisRun.morphologyModel(runtime.State.session.cache,1);
            testCase.verifyEqual(numel(findall(windowNoise,'Type','line')),numel(firstModel.noiseBeats));
            e=result.windows(1).extraction;
            testCase.verifyEqual(e.bandResidualNoise+e.restoredResidualNoise,e.noise,AbsTol=1e-12);
            testCase.verifyEqual(e.compressedRaw-e.noise,e.compressedSignal,AbsTol=1e-12);
            runtime.invokeAction('exportSegments');runtime.invokeAction('exportEcgNext');runtime.invokeAction('exportStatistics');
            exportedStats=readtable(statsPath,'TextType','string');
            testCase.verifyEqual(exportedStats,result.statistics,AbsTol=1e-10);
            csv=readtable(csvPath,'TextType','string');saved=load(matPath,'ecgNext');
            testCase.verifyEqual(csv,result.perBeat,AbsTol=1e-10);
            testCase.verifyEqual(saved.ecgNext,result);
            runtime.applyControlValue('roiEnd',10);
            testCase.verifySubstring(runtime.State.session.analysisStatus,"Settings changed");
            runtime.invokeAction('analyze');
            testCase.verifyFalse(runtime.State.session.cache.ecgNext.ok);
            testCase.verifySubstring(runtime.State.session.analysisStatus,"30 seconds");
            runtime.applyControlValue('channel',"Motion");
            testCase.verifyEmpty(runtime.State.session.cache.ecgNext);
            testCase.verifyEmpty(runtime.State.session.cache.events);
            % Raw-recording inspection must no longer move per-beat axes.
            rawAxis=findall(runtime.figureHandle(),'Tag','resultsAxes.wave');
            independentLimits=noiseAxis.XLim;
            xlim(rawAxis,[2 4]);testCase.verifyEqual(noiseAxis.XLim,independentLimits);
            runtime.applyControlValue('timeColumn',"missing_clock");
            runtime.invokeAction('refreshImport');
            testCase.verifyEmpty(runtime.State.session.cache.signal);
            testCase.verifyEqual(runtime.State.project.parameters.roiEnd,0);
            testCase.verifyEqual(string(runtime.figureHandle().Visible),"off");
            runtime.close();
            logs=dir(fullfile(folder,'sessions','*','events-*.jsonl'));
            content="";
            for k=1:numel(logs),content=content+string(fileread(fullfile(logs(k).folder,logs(k).name)));end
            testCase.verifySubstring(content,'ecg_print.analysisrun.ecgnext.completed');
            testCase.verifySubstring(content,'ecg_print.analysisrun.ecgnext.unavailable');
            testCase.verifySubstring(content,'measuredBeatCount');
        end
        function switchingRecordingsRefitsPreviewAndClearsAppliedResult(testCase)
            % Independent oracle: two source durations and native plotted data.
            folder=testCase.applyFixture(matlab.unittest.fixtures.TemporaryFolderFixture).Folder;
            mkdir(fullfile(folder,'first'));mkdir(fullfile(folder,'second'));
            first=ecgWorkflowProject(string(fullfile(folder,'first')),40);
            second=ecgWorkflowProject(string(fullfile(folder,'second')),6);
            definition=ecg_print.definition();
            journal=labkittest.temporarySessionJournal(definition,folder);
            runtime=labkittest.createMatlabRuntime(definition,first,struct(),journal);
            cleanup=onCleanup(@()runtime.close());
            runtime.applyControlValue('channel',"ECG");runtime.invokeAction('analyze');
            ax=findall(runtime.figureHandle(),'Tag','resultsAxes.wave');
            xlim(ax,[30 35]);
            revision=runtime.State.session.cache.plotViewRevision;
            runtime.applyFileSelection('recording',second.inputs.sources.path,1);
            testCase.verifyEmpty(runtime.State.session.cache.ecgNext);
            testCase.verifyGreaterThan(runtime.State.session.cache.plotViewRevision,revision);
            testCase.verifyEqual(runtime.State.project.parameters.roiEnd,6,AbsTol=1e-10);
            testCase.verifyEqual(ax.XLim,[0 6],AbsTol=1e-10);
            lines=findall(ax,'Type','line');
            testCase.verifyEqual(max([lines.XData]),6,AbsTol=1e-10);
            xlim(ax,[2 4]);
            runtime.applyFileSelection('recording',second.inputs.sources.path,1);
            testCase.verifyEqual(ax.XLim,[0 6],AbsTol=1e-10);
            revision=runtime.State.session.cache.plotViewRevision;
            runtime.applyFileSelection('recording',first.inputs.sources.path,1);
            testCase.verifyGreaterThan(runtime.State.session.cache.plotViewRevision,revision);
            testCase.verifyEqual(ax.XLim,[0 40],AbsTol=1e-10);
            testCase.verifyGreaterThanOrEqual(runtime.State.project.parameters.roiEnd,39.9);
            testCase.verifyLessThanOrEqual(runtime.State.project.parameters.roiEnd,40);
        end
    end
end
function result=choose(name,csvPath,matPath,statsPath)
if string(name)=="ecg_statistics.csv"
    result=labkit.app.dialog.Choice(statsPath);
elseif string(name)=="ecg_beats.csv"
    result=labkit.app.dialog.Choice(csvPath);
else
    result=labkit.app.dialog.Choice(matPath);
end
end
