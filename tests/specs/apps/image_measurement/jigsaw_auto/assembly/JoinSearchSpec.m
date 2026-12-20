classdef JoinSearchSpec < matlab.unittest.TestCase
    methods (Test, TestTags = {'Contract:source','Env:headless'})
        function checksOnlyAnIsolatedNeighborExchange(testCase)
            board=reshape(1:4:24,2,3);
            swapped=board;
            swapped([1 2])=board([2 1]);
            costs=zeros(24);
            rim=zeros(24,1);
            mate=(1:24)';
            check=@(candidate)jigsaw_auto.assembly.verifyExchange(board,candidate,mate,costs,rim);
            testCase.verifyEqual(check(swapped),board);
            rotated=4*floor((rot90(swapped)-1)/4)+2;
            testCase.verifyEqual(check(rotated),board);
            turned=board;
            turned([1 2])=turned([1 2])+1;
            testCase.verifyEqual(check(turned),turned);
            distant=board;
            distant([1 6])=board([6 1]);
            testCase.verifyEqual(check(distant),distant);
            % Reciprocal vertical contact between the swapped cells.
            mate([1 7])=[7 1];
            testCase.verifyEqual(jigsaw_auto.assembly.verifyExchange( ...
                board,swapped,mate,costs,rim),swapped);
            % A tie may proceed when the independent edge model improves.
            mate=(1:24)';
            costs(5,3)=1;
            testCase.verifyEqual(jigsaw_auto.assembly.verifyExchange( ...
                board,swapped,mate,costs,rim),swapped);
        end

        function checksAlternativeMaskTriggerAtAspectBoundary(testCase)
            testCase.verifyTrue(jigsaw_auto.assembly.compactGrid(18));
            testCase.verifyFalse(jigsaw_auto.assembly.compactGrid(21));
            testCase.verifyFalse(jigsaw_auto.assembly.compactGrid(0));
            testCase.verifyFalse(jigsaw_auto.assembly.compactGrid(97));
        end

        function preservesTilesAndExcludesRejectedPair(testCase)
            r=jigsaw_auto.assembly.exampleBoard();
            repeat=jigsaw_auto.assembly.exampleBoard();
            testCase.verifyEqual(repeat.board,r.board);
            revised=jigsaw_auto.assembly.reconsider(r,1);
            testCase.verifyEqual(sort(ceil(revised.board(:)/4)),(1:6)');
            testCase.verifyFalse(ismember(sort(r.pairs(1,:)),sort(revised.pairs,2),'rows'));
            testCase.verifyEqual(revised.matrix,r.matrix);
            testCase.verifyEqual(revised.blocked,sort(r.pairs(1,:)));
        end
    end
end
