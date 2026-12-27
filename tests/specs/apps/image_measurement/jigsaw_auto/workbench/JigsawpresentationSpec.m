classdef JigsawpresentationSpec < matlab.unittest.TestCase
    methods (Test, TestTags = {'Contract:presentation','Env:headless'})
        function selectionFollowsRotatedLabels(testCase)
            pixels = ones(5,8,3,'single');
            labels = uint32([ones(5,3)*105 zeros(5,2) ones(5,3)*501]);
            first = jigsaw_auto.workbench.markSelection(pixels,labels,105,501,true);
            testCase.verifyGreaterThan(first(2,2,3),first(2,2,1));
            testCase.verifyEqual(first(2,7,:),pixels(2,7,:));
            both = jigsaw_auto.workbench.markSelection(rot90(pixels),rot90(labels),105,501,false);
            testCase.verifyGreaterThan(both(7,2,3),both(7,2,1));
            testCase.verifyGreaterThan(both(2,2,1),both(2,2,3));
            testCase.verifyEqual(pixels,ones(5,8,3,'single'));
        end
        function declaresReviewActions(testCase)
            plan = labkittest.inspectDefinition(jigsaw_auto.definition());
            ids = string({plan.Nodes.Id});
            testCase.verifyTrue(all(ismember(["photos","solve","next","previous","reject","score","note"],ids)));
        end
    end
end
