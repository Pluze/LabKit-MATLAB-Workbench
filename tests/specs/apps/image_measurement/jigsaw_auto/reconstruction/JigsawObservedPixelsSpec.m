classdef JigsawObservedPixelsSpec < matlab.unittest.TestCase
    methods (Test, TestTags = {'Contract:source', 'Env:headless'})
        function verifiesObservedPixels(testCase)
            tiles={zeros(16,16,3),ones(16,16,3)};
            m=false(16);m(5:12,5:12)=true;
            [image,labels]=jigsaw_auto.reconstruction.composeLayout([5 1],tiles,{m m},[]);
            testCase.verifyEqual(labels,uint32([2*ones(8) ones(8)]));
            testCase.verifyEqual(image(:,:,1),single([ones(8) zeros(8)]));
        end
    end
end
