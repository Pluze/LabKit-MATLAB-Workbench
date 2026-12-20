classdef JigsawPixelGeometrySpec < matlab.unittest.TestCase
    methods (Test, TestTags = {'Contract:source', 'Env:headless'})
        function verifiesPixelGeometry(testCase)
            mask=logical(eye(4));
            eight=jigsaw_auto.pixels.components(mask);
            four=jigsaw_auto.pixels.components(mask,4);
            testCase.verifyEqual([eight.NumObjects four.NumObjects],[1 4]);
            mask=false(4);mask(1)=true;
            [d,idx]=jigsaw_auto.pixels.distance(mask);
            testCase.verifyEqual(d(4,3),single(sqrt(13)));
            testCase.verifyEqual(idx(4,3),uint32(1));
            a=uint8([10 20;30 40]);
            testCase.verifyEqual(jigsaw_auto.pixels.resize(a,2,'nearest'),repelem(a,2,2));
        end
    end
end
