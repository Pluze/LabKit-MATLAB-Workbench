classdef RamanScientificSpec < matlab.unittest.TestCase
    methods (Test, TestTags = {'Contract:scientific', 'Env:headless'})
        function triangleAndBand(testCase)
            p = raman.initialData().settings;
            p.lambda = 0;
            p.window = 0;
            x = (1400:0.5:1490)';
            t = struct("x",x,"y",max(0,10-abs(x-1440)));
            r = raman.analysisRun.analyze(t,p);
            testCase.verifyEqual(r.peaks,[81 1440 10 10 10]);
            testCase.verifyEqual(r.band,[1440 10 100]);
            testCase.verifyEqual(max(r.normalized),1);
            p.minWidth = 21;
            p.low = 1300;
            r = raman.analysisRun.analyze(t,p);
            testCase.verifyEmpty(r.peaks);
            testCase.verifyTrue(all(isnan(r.normalized)));
        end

        function centeredPlateausAndShoulders(testCase)
            p = raman.initialData().settings;
            p.lambda = 0;
            p.window = 0;
            p.minWidth = 1;
            p.noiseFactor = 0;
            y = [0;2;4;4;2;3;2;0;1;1;1;0];
            s = struct("x",(1:numel(y))',"y",y);
            r = raman.analysisRun.analyze(s,p);
            [mask,prom] = islocalmax(y,"FlatSelection","center");
            testCase.verifyEqual(r.peaks(:,1),find(mask));
            testCase.verifyEqual(r.peaks(:,4),prom(mask));
            s.y = zeros(size(y));
            r = raman.analysisRun.analyze(s,p);
            testCase.verifyEmpty(r.peaks);
        end

        function cubicAndOffset(testCase)
            p = raman.initialData().settings;
            p.lambda = 0;
            x = (1:100)';
            t = struct("x",x,"y",(x/100).^3);
            r = raman.analysisRun.analyze(t,p);
            testCase.verifyEqual(r.smooth,t.y,AbsTol=1e-11);
            p.lambda = 1e4;
            t.y = exp(-((x-50)/5).^2);
            u = t;
            u.y = u.y+5;
            r = raman.analysisRun.analyze([t u],p);
            testCase.verifyEqual(r(1).corrected,r(2).corrected,AbsTol=1e-7);
            testCase.verifyGreaterThan(r(1).corrected(50),0.8);
            p.window = 10;
            testCase.verifyError(@()raman.analysisRun.analyze(t,p),"raman:Window");
        end
    end
end
