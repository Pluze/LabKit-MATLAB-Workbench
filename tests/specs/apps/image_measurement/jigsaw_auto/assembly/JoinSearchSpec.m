classdef JoinSearchSpec < matlab.unittest.TestCase
    methods (Test, TestTags = {'Contract:source','Env:headless'})
        function recoversPaperForegroundUnderUnevenLight(testCase)
            % The renderer knows which source cut supplied each camera pixel.
            % Thresholding brightness alone would also select the shaded paper.
            art=repmat(reshape([.12 .26 .58],1,1,3),128,128);
            [photo,labels]=tabletopPhoto(art,[4 4],213,38,.24,.6,1.79);
            mask=jigsaw_auto.sourceFiles.paperMask(photo);
            overlap=nnz(mask & labels>0)/nnz(mask | labels>0);
            testCase.verifyGreaterThan(overlap,.80);
        end

        function gradesAndConstrainsShuffledArtwork(testCase)
            [x,y]=meshgrid(linspace(0,1,192),linspace(0,1,128));
            art=cat(3,x,y,x.*y);
            r=jigsaw_auto.assembly.challenge(art,[2 3],17);
            testCase.verifyEqual(r.image,single(art),AbsTol=single(1e-6));
            testCase.verifyTrue(r.score.exact);
            % Opposite corners cannot be neighbors in the true arrangement.
            corners=ceil(r.board([1 end])/4);
            fixed=jigsaw_auto.assembly.reconsider(r,1,corners);
            testCase.verifyTrue(ismember(sort(corners),sort(fixed.pairs,2),'rows'));
            testCase.verifyFalse(fixed.score.exact);
            [~,join]=ismember(sort(corners),sort(fixed.pairs,2),'rows');
            testCase.verifyError(@()jigsaw_auto.assembly.reconsider(fixed,join),"jigsaw_auto:Conflict");
            testCase.verifyEqual(jigsaw_auto.assembly.turnBoard([1 0;6 11],1),[0 12;2 7]);
        end

        function preservesMultipleLocksAndRejectsImpossibleDegree(testCase)
            % No slot on a two-row board has four neighbors.
            board = jigsaw_auto.assembly.exampleBoard();
            first = jigsaw_auto.assembly.reconsider(board,1,[1 2]);
            second = jigsaw_auto.assembly.reconsider(first,1,[1 3]);
            expected = [1 2;1 3];
            testCase.verifyTrue(all(ismember(expected,sort(second.pairs,2),'rows')));
            impossible = [expected;1 4;1 5];
            testCase.verifyEmpty(jigsaw_auto.assembly.searchFrame( ...
                board.matrix,board.rim,[2 3],1400,impossible));
        end

        function replaysRegionSearchWithoutLosingPieces(testCase)
            % Neutral region factors isolate edge costs. Check the complete
            % pose permutation and the final objective under a fixed seed.
            stream = RandStream('mt19937ar','Seed',19);
            initial = reshape(1:4:24,2,3);
            costs = rand(stream,24);
            costs = costs + costs';
            rim = 10*rand(stream,24,1);
            region = struct('Z',zeros(24,4,5),'T',zeros(24,24,3), ...
                'ok',true(24),'weight',1);
            search = @() jigsaw_auto.assembly.globalSearch( ...
                initial,costs,rim,19,300,@(~)[],region,[],[]);
            [board,value] = search();
            [repeat,secondValue] = search();
            testCase.verifyEqual(sort(ceil(board(:)/4)),(1:6)');
            testCase.verifyEqual(repeat,board);
            testCase.verifyEqual(secondValue,value);
        end

        function registersUnequalTornEdges(testCase)
            [x,y]=meshgrid(1:184,1:122);
            left=x<=78+round(12*sin(y/10)+5*cos(y/4)+3*sin(y/2));
            art=cat(3,x/184,y/122,.3+sin(x/20).*cos(y/10)/5);
            pieces={art(:,1:105,:),rot90(art(:,50:end,:))};
            masks={left(:,1:105),rot90(~left(:,50:end))};
            r=jigsaw_auto.assembly.fragments(pieces,masks);
            testCase.verifyEqual(r.connections,[1 2]);
            % A one-pixel alignment tolerance over the 122-pixel cut.
            testCase.verifyLessThan(abs(r.rotation(2)-1i)*122,1);
            testCase.verifyLessThan(abs(r.shift(2)-r.shift(1)-185),1);
            testCase.verifyEqual(unique(r.labels(r.labels>0)),uint32([1;2]));
        end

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
