classdef JigsawTableForegroundSpec < matlab.unittest.TestCase
    methods (Test, TestTags = {'Contract:source', 'Env:headless'})
        function recoversWeakChromaWithoutIncludingTheTable(testCase)
            image=repmat(uint8(140),160,160,3);
            image(41:120,41:120,1)=143;
            coarse=jigsaw_auto.sourceFiles.tableMask(image,1);
            fine=jigsaw_auto.sourceFiles.tableMask(image,3);
            testCase.verifyFalse(coarse(80,80));
            testCase.verifyTrue(fine(80,80));
            testCase.verifyFalse(any(fine(1:20,:),'all'));
            testCase.verifyEqual(jigsaw_auto.sourceFiles.tableMask(image,3),fine);
        end

        function verifiesTableForeground(testCase)
            a=repmat(uint8(140),160,160,3);
            a(41:120,41:120,1)=240;
            mask=jigsaw_auto.sourceFiles.tableMask(a);
            testCase.verifyTrue(mask(80,80));
            testCase.verifyFalse(mask(10,10));
        end
    end
end
