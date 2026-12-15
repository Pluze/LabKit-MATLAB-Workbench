classdef RamanPresentationSpec < matlab.unittest.TestCase
    methods (Test, TestTags = {'Contract:presentation', 'Env:headless'})
        function comparesMatchingGrids(testCase)
            x = (1:30)';
            s = struct("name","Trace","x",x,"y",x);
            p = raman.initialData().settings;
            p.lambda = 0;
            r = raman.analysisRun.analyze(s,p);
            u = r;
            u.smooth = flipud(r.smooth);
            v = r;
            v.x = x+1;
            [summary,peaks] = raman.workbench.tables([r u v]);
            testCase.verifyEmpty(peaks);
            r.peaks = [15 15 100 50 7];
            r.band = [15 100 500];
            [band,peaks] = raman.workbench.tables(r);
            testCase.verifyEqual(band{1,2},'15.000');
            testCase.verifyEqual(peaks{1,2},'15.000');
            testCase.verifyEqual(summary{2,5},-1,AbsTol=1e-12);
            testCase.verifyTrue(isnan(summary{3,5}));
        end
    end
end
