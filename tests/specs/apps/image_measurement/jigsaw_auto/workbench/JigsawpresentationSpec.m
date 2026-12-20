classdef JigsawpresentationSpec < matlab.unittest.TestCase
    methods (Test, TestTags = {'Contract:presentation','Env:headless'})
        function declaresReviewActions(testCase)
            plan = labkittest.inspectDefinition(jigsaw_auto.definition());
            ids = string({plan.Nodes.Id});
            testCase.verifyTrue(all(ismember(["photos","solve","next","previous","reject","score","note"],ids)));
        end
    end
end
