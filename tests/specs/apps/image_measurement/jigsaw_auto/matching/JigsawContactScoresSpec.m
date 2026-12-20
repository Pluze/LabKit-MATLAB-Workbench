classdef JigsawContactScoresSpec < matlab.unittest.TestCase
    methods (Test, TestTags = {'Contract:source', 'Env:headless'})
        function rejectsThinContoursBeforeColorSampling(testCase)
            frame.im={zeros(181,181,3)};
            mask=false(181);
            mask(41:141,90)=true;
            frame.mask={mask};
            testCase.verifyError(@()jigsaw_auto.matching.photoEvidence( ...
                repmat(frame,1,3)), 'jigsaw_auto:InsufficientInterior');
        end
        function verifiesContactScores(testCase)
            tiles=repmat({uint8(100*ones(64,64,3))},1,4);
            h=zeros(16,32);h(1,14:19)=.1;h(5,14:19)=-.1;
            [D,flat]=jigsaw_auto.matching.contactModel(tiles,h);
            testCase.verifyTrue(all(isinf(D(1,1:4))));
            testCase.verifyEqual(D(1,5),D(5,1));
            testCase.verifyGreaterThan(flat(1),flat(2));
        end
    end
end
