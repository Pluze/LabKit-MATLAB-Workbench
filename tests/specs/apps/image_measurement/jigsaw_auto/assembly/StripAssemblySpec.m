classdef StripAssemblySpec < matlab.unittest.TestCase
    methods (Test, TestTags = {'Contract:source','Env:headless'})
        function exchangesAndTurnsRunsInOneMove(testCase)
            % A single turn or a straight exchange leaves a costly edge.
            % Each target instead replaces three unit cuts by zero cuts.
            n = 8;
            path.state = 1:n;
            path.height = 140;
            path.width = 12*ones(1,n);
            path.spacing = path.width;
            path.margin = 10*ones(1,2*n);
            path.margin([n n+1]) = 0;
            flip = [n+1:2*n 1:n];
            targets = [1 2 13 12 3 6 7 8;1 4 5 11 10 6 7 8;1 11 10 13 12 6 7 8];
            for row=1:size(targets,1)
                expected = targets(row,:);
                path.cost = 10*ones(2*n);
                for step=1:2
                    order = path.state;
                    if step==2
                        order = expected;
                    end
                    for k=1:n-1
                        a = order(k);
                        b = order(k+1);
                        path.cost(a,b) = 2-step;
                        path.cost(flip(b),flip(a)) = 2-step;
                    end
                end
                [links,order] = jigsaw_auto.assembly.stripChain(path,zeros(0,2),zeros(0,2));
                testCase.verifyEqual(order,expected);
                testCase.verifyEqual(links(1:n-1,3),zeros(n-1,1));
            end
        end

        function levelsOnlyAlongPaperAndRotatesWithThePage(testCase)
            % The original exposure changes across strips. The line
            % across the page must retain its contrast after correction.
            paper = ones(80,12,3,'single');
            paper(21:23,:,:) = .25;
            light = single(repelem([.5 .75 1],4));
            observed = paper.*light;
            expected = .75*paper;
            for turns=0:3
                actual = jigsaw_auto.assembly.levelPaper(rot90(observed,turns),turns);
                testCase.verifyEqual(actual,rot90(expected,turns),'AbsTol',single(2e-7));
            end
        end

        function readsPhotographedStrokesAcrossNarrowStrips(testCase)
            [x,y] = meshgrid(1:8,1:420);
            line = mod(y,21);
            letters = (line>5 & line<13 & mod(x,3)>0) | (line>2 & line<13 & x==2);
            order = [1 6 3 8];
            inks = cell(1,4);
            for k=1:4
                ink = 1-(.45+.1*k)*(1-.8*double(letters));
                inks{k} = rot90(ink,2*(order(k)>4));
            end
            votes = jigsaw_auto.assembly.baselineVotes(inks,8*ones(1,4),420,order);
            testCase.verifyGreaterThan(sum(votes),2*norm(votes));
            opposite = mod(order(end:-1:1)+3,8)+1;
            reverse = jigsaw_auto.assembly.baselineVotes(inks,8*ones(1,4),420,opposite);
            testCase.verifyEqual(reverse,-flipud(votes));
        end

        function rejoinsSeparateScansAndKeepsEditsAfterTurning(testCase)
            % Known source columns check direction, unequal widths and
            % exact pixels. A second geometric fit would introduce seams.
            directory = testCase.applyFixture(matlab.unittest.fixtures.TemporaryFolderFixture);
            order = [6 3 7 1 5 2 8 4];
            widths = [33 38 30 34 40 37 31 42];
            starts = [0 cumsum(widths)];
            paths = fullfile(directory.Folder,compose("piece%d.png",1:numel(order)));
            [x,y] = meshgrid(1:starts(end),1:360);
            page = uint8(205+24*sin(x/7+y/9)+16*cos(hypot(x-73,y-82)/5)+10*sin(x/23-y/7));
            for k=1:numel(order)
                id = order(k);
                piece = page(:,starts(id)+1:starts(id+1));
                piece = rot90(piece,2*mod(k,2));
                imwrite([piece;repmat(piece(end,:),mod(k,5),1)],paths(k));
            end
            [cuts,rim] = jigsaw_auto.sourceFiles.fragments(paths);
            result = jigsaw_auto.assembly.photoFragments(cuts,rim);
            actual = uint8(255*result.image(:,:,1));
            testCase.verifyTrue(isequal(actual,page) || isequal(actual,rot90(page,2)));
            testCase.verifyClass(result.labels,'uint32');
            testCase.verifyEqual(unique(result.labels),uint32((1:numel(order)).'));
            % Exchanging a run must retain an existing lock, respect an
            % exclusion and return to the display orientation.
            rotated = jigsaw_auto.assembly.turnFragments(result,1);
            locked = rotated.pairs(1,:);
            pinned = jigsaw_auto.assembly.reconsider(rotated,1,locked);
            changed = jigsaw_auto.assembly.reconsider(pinned,2);
            testCase.verifyTrue(ismember(locked,changed.pairs,'rows'));
            testCase.verifyFalse(ismember(rotated.pairs(2,:),changed.pairs,'rows'));
            testCase.verifyEqual(changed.turns,1);
            testCase.verifySize(changed.labels,fliplr(size(page)));
            testCase.verifyError(@() jigsaw_auto.assembly.reconsider(pinned,1),"jigsaw_auto:Conflict");
            ends = [find(order==1) find(order==numel(order))];
            revised = jigsaw_auto.assembly.reconsider(changed,1,ends);
            testCase.verifyTrue(all(ismember([locked;sort(ends)],revised.pairs,'rows')));
        end

        function estimatesTextDirectionFromAlignedBaselines(testCase)
            % Each repeated line starts with a few tall strokes. All
            % stems stop at the same baseline. Most inputs are inverted.
            count = 10;
            [x,y] = meshgrid(1:32,1:440);
            line = mod(y,22);
            ink = (line>5 & line<13 & mod(x,3)>0) | (line>2 & line<13 & mod(x,9)==1);
            tile = repmat(1-double(ink),1,1,3);
            pages = cell(1,count);
            trace = cell(1,count);
            stream = RandStream('mt19937ar','Seed',371);
            edge = movmean(randn(stream,size(tile,1),count+1),8,1);
            edge(:,[1 end]) = 0;
            inverted = mod(1:count,3)~=0;
            for k=1:count
                turns = 2*inverted(k);
                pages{k} = rot90(tile,turns);
                trace{k} = rot90([-edge(:,k) edge(:,k+1)],turns);
            end
            path = jigsaw_auto.assembly.scanEvidence(pages,32*ones(1,count),trace);
            result = jigsaw_auto.assembly.stripLayout(pages,{},path,zeros(0,2),zeros(0,2));
            testCase.verifyTrue(result.readingCue);
            testCase.verifyEqual(result.rotation,1-2*inverted);
            testCase.verifyEqual(result.image,single(repmat(tile,1,count,1)));
        end

        function matchesPhysicalKnifeTracesOnBlankStrips(testCase)
            % The two sides of each constructed cut share a boundary.
            % Photometric ranking alone cannot order the blank interiors.
            directory = testCase.applyFixture(matlab.unittest.fixtures.TemporaryFolderFixture);
            order = [4 7 1 10 5 8 3 2 9 6];
            n = numel(order);
            paths = fullfile(directory.Folder,compose("cut%d.png",1:n));
            x = repmat(1:86,960,1);
            stream = RandStream('mt19937ar','Seed',172);
            edges = round(12*movmean(randn(stream,size(x,1),n+1),18,1));
            edges(:,[1 end]) = 0;
            for k=1:n
                id = order(k);
                paper = x>=14+edges(:,id) & x<74+edges(:,id+1);
                imwrite(rot90(uint8(240*paper),2*mod(k,2)),paths(k));
            end
            [cuts,rim] = jigsaw_auto.sourceFiles.fragments(paths);
            result = jigsaw_auto.assembly.photoFragments(cuts,rim);
            testCase.verifyFalse(result.readingCue);
            testCase.verifyEqual(abs(diff(order(result.pairs),1,2)),ones(n-1,1));
            testCase.verifyEqual(result.rotation(result.pairs(:,1)).*result.rotation(result.pairs(:,2)), ...
                (-1).^sum(result.pairs,2).');
        end
    end
end
