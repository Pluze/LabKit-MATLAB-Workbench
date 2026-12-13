classdef MapStateSpec < matlab.unittest.TestCase
    methods (Test,TestTags={'Contract:presentation','Env:headless'})
        function sweatShowsWithinLayoutRelativeExposure(tc)
            r = struct("normal",[-3 1;4 2]);
            [map,~,unit] = iontophoresis_design.analysis.mapData(r,"Anodal exposure",1);
            tc.verifyEqual(map,[0 0.25;1 0.5]);
            tc.verifyEqual(unit,"Relative to peak (unitless)");
        end
    end
end
