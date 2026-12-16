classdef RamanResultSpec < matlab.unittest.TestCase
    methods (Test, TestTags = {'Contract:result', 'Env:headless'})
        function preservesSettingsAndRows(testCase)
            x = (1400:1490)';
            s = struct("name","Scan","source","Series","x",x,"y",max(0,15-abs(x-1440)));
            p = raman.initialData().settings;
            p.lambda = 0;
            p.window = 0;
            data = raman.resultFiles.resultsTable(raman.analysisRun.analyze(s,p),p);
            testCase.verifyEqual(data.Raw,s.y);
            testCase.verifyEqual(find(isfinite(data.Prominence)),41);
            testCase.verifyEqual(data.Width_cm1(41),15);
            testCase.verifyEqual(unique(data.minWidth),p.minWidth);
        end
    end
end
