classdef JoinSearchSpec < matlab.unittest.TestCase
    methods (Test, TestTags = {'Contract:source','Env:headless'})
        function restoresSwappedInteriorBands(testCase)
            % All vertical joins survive the swap. A smooth horizontal
            % ramp independently determines how the two runs connect.
            pitch = 16;
            labels = repelem(reshape(1:12,2,6),pitch,pitch);
            order = [1 4 5 2 3 6];
            [x,y] = meshgrid(1:6,1:2);
            centers = pitch*complex(x(:).',y(:).');
            columns = reshape(1:96,pitch,6);
            image = repmat(reshape(columns(:,order),1,[])/96,32,1,3);
            shift = jigsaw_auto.assembly.bandOffsets(image,labels,centers,pitch);
            expected = pitch*repelem(order-(1:6),2);
            testCase.verifyEqual(shift,expected);
            aligned = repmat((1:96)/96,32,1,3);
            testCase.verifyEmpty(jigsaw_auto.assembly.bandOffsets(aligned,labels,centers,pitch));
            testCase.verifyEqual(jigsaw_auto.assembly.bandOffsets( ...
                permute(image,[2 1 3]),labels.',1i*conj(centers),pitch),1i*expected);
        end

        function verifiesMeasuredLoopsBeforeUsingFittedCoordinates(testCase)
            masks = repmat({true(16)},1,4);
            pairs = [1 2;2 3;3 4;1 4];
            links = [pairs ones(4,2) zeros(4,1) [16;0;-16;0] [0;16;0;16]];
            visible = true(4,1);
            pose = ones(1,4);
            placed = [0 16 16+16i 16i];
            testCase.verifyEqual(jigsaw_auto.assembly.pathSupport( ...
                links,pairs,visible,masks,pose,placed),ones(4,1));
            % A good local loop cannot vouch for another global turn.
            testCase.verifyEqual(jigsaw_auto.assembly.pathSupport( ...
                links,pairs,visible,masks,[1 1i 1 1],placed),zeros(4,1));
            % One hidden edge leaves a tree, even with duplicate windows.
            visible(2) = false;
            testCase.verifyEqual(jigsaw_auto.assembly.pathSupport( ...
                [links;links],pairs,visible,masks,pose,placed),zeros(4,1));
            % Identical graph topology cannot certify a wrong local turn.
            links(4,4:5) = [0 1];
            testCase.verifyEqual(jigsaw_auto.assembly.pathSupport( ...
                links,pairs,true(4,1),masks,pose,placed),zeros(4,1));
        end

        function keepsJointClosureThroughBeamPruning(testCase)
            % A cheap partial column can force an expensive fourth
            % corner. All 4! * 4^4 oriented boards fit the wide search.
            stream = RandStream('mt19937ar','Seed',4);
            distance = rand(stream,16);
            distance = distance+distance.';
            piece = ceil((1:16)/4);
            distance(piece==piece.') = inf;
            relative = distance-.5*(min(distance,[],2)+min(distance));
            edge = @(x,d) x-mod(x-1,4)+mod(x-1+d,4);
            widths = [3 3 6144];
            scores = zeros(1,3);
            for k=1:3
                % A pre-scored square must be compared with the same
                % objective as the exhaustive uncalibrated search.
                input = distance;
                if k==2
                    input = relative;
                end
                layout = jigsaw_auto.assembly.searchFrame( ...
                    input,zeros(16,1),[2 2],widths(k),[],k==2);
                a = [edge(layout(1,:),2) edge(layout(:,1).',1)];
                b = [layout(2,:) edge(layout(:,2).',3)];
                scores(k) = sum(relative(a+16*(b-1)));
            end
            testCase.verifyGreaterThan(scores(1),scores(3));
            testCase.verifyEqual(scores(2),scores(3),'AbsTol',1e-12);
        end

        function preservesDistinctiveSeamsAgainstTiedMargins(testCase)
            % Only one pairing has evidence above the tied alternatives.
            % Renormalizing each endpoint would erase the negative cost.
            costs = zeros(16);
            piece = ceil((1:16)/4);
            costs(piece==piece.') = inf;
            costs(4,16) = -1;
            costs(16,4) = -1;
            pairs = jigsaw_auto.assembly.boardPairs(costs,2,zeros(16,1),costs);
            testCase.verifyTrue(ismember([4 16],sort(pairs,2),'rows'));
        end

        function comparesFacingGradientsOnFlatAndTexturedEdges(testCase)
            % Reverse the traversal on the facing piece. A repeated
            % edge in the same traversal direction is a false match.
            ramp = linspace(.2,.8,15);
            outer = repmat([ramp;fliplr(ramp);ramp;zeros(1,15)],1,1,3);
            cost = jigsaw_auto.assembly.gradientCosts(outer,outer,false);
            testCase.verifyEqual(cost,cost.');
            testCase.verifyTrue(all(isfinite(cost(:))));
            testCase.verifyEqual(cost(1,2),0);
            testCase.verifyLessThan(cost(1,2),cost(1,3));
            inner = outer;
            inner(1,:,:) = inner(1,:,:)-.01;
            changed = jigsaw_auto.assembly.gradientCosts(outer,inner,false);
            testCase.verifyGreaterThan(changed(1,2),cost(1,2));
        end

        function prefersOneHighlightToAConsistentMismatch(testCase)
            % One saturated sample should not make a matching gray edge
            % worse than a band with an offset across its entire length.
            bands = repmat([.4;.4;.45],1,21,3);
            bands(2,11,:) = 1;
            cost = jigsaw_auto.assembly.gradientCosts(bands,bands,false);
            testCase.verifyLessThan(cost(1,2),cost(1,3));
        end

        function checksTextureInsideBothFaces(testCase)
            labels = [ones(20,10) 2*ones(20,10)];
            ramp = repmat((1:20)'/20,1,20,3);
            [aligned,support] = jigsaw_auto.assembly.seamSupport(ramp,labels);
            reversed = ramp;
            reversed(:,11:end,:) = flip(ramp(:,11:end,:),1);
            % Identical blurred edge pixels cannot conceal a reversed band.
            reversed(:,10:11,:) = ramp(:,10:11,:);
            testCase.verifyEqual(aligned,1);
            testCase.verifyEqual(support,[0 1;0 0]);
            [score,wrong] = jigsaw_auto.assembly.seamSupport(reversed,labels);
            testCase.verifyLessThan(score,aligned);
            testCase.verifyLessThan(wrong(1,2),support(1,2));
            labels(:,10) = 0;
            [~,gap] = jigsaw_auto.assembly.seamSupport(ramp,labels);
            testCase.verifyEqual(gap,zeros(2));
            testCase.verifyEqual(jigsaw_auto.assembly.seamSupport(ramp,ones(20)),0);
        end

        function sharesCutPositionsWhenFaceSizesDiffer(testCase)
            [cuts,key] = cutGrid([29 52 39],[48 27]);
            % Two segmented sides stop three pixels inside the print.
            % The original photograph still records the cut locations.
            cuts.masks{2}(:,end-2:end) = false;
            cuts.masks{5}(1:3,:) = false;
            result = jigsaw_auto.assembly.rectanglePlane(cuts);
            testCase.assertNotEmpty(result);
            grade = jigsaw_auto.assembly.gradeFragments(result,key);
            testCase.verifyTrue(grade.exact);
            % A tenth of a pixel distinguishes fitting the edges from
            % propagating the three-pixel mask error into the next cell.
            testCase.verifyLessThan(grade.pixelRMSE,.1);
            testCase.verifySize(result.labels,[75 120]);
            testCase.verifyTrue(all(result.labels(:)>0));
            fixed = result.pairs(1,:);
            locked = jigsaw_auto.assembly.reconsider(result,[],fixed);
            testCase.verifyTrue(ismember(fixed,locked.pairs,'rows'));
            testCase.verifyEqual(locked.labels,result.labels);
        end

        function assemblesFlatFacesWithoutTabOrGridHints(testCase)
            pitch = 36;
            [cuts,key] = cutGrid([36 36 36],[36 36]);
            result = jigsaw_auto.assembly.rectanglePlane(cuts);
            testCase.assertNotEmpty(result);
            grade = jigsaw_auto.assembly.gradeFragments(result,key);
            testCase.verifyTrue(grade.exact);
            testCase.verifyLessThan(grade.pixelRMSE,.1);
            testCase.verifySize(result.pairs,[7 2]);
            % Equal cells share one lattice even after a manual correction.
            testCase.verifyTrue(all(result.labels(:)>0));
            testCase.verifyEqual(sort(size(result.labels)),[2 3]*pitch);
            fixed = result.pairs(end,:);
            locked = jigsaw_auto.assembly.reconsider(result,[],fliplr(fixed));
            testCase.verifyTrue(ismember(fixed,locked.pairs,'rows'));
            seam = find(~ismember(locked.pairs,fixed,'rows'),1);
            excluded = locked.pairs(seam,:);
            revised = jigsaw_auto.assembly.reconsider(locked,seam);
            testCase.verifyFalse(ismember(excluded,revised.pairs,'rows'));
            testCase.verifyTrue(ismember(fixed,revised.pairs,'rows'));
            testCase.verifyEqual(revised.matrix,result.matrix);
            testCase.verifyTrue(all(revised.labels(:)>0));
            % A circular outline is not evidence for a fourth straight side.
            [x,y] = meshgrid(1:pitch);
            cuts.masks{1} = hypot(x-18,y-18)<16;
            testCase.verifyEmpty(jigsaw_auto.assembly.rectanglePlane(cuts));
            % The same hole must be rejected when the original camera
            % image also shows the surface around the circular piece.
            tile = cuts.images{1};
            tile(repmat(~cuts.masks{1},1,1,3)) = .9;
            cuts.images{1} = tile;
            rows = cuts.origins(1,3)+(0:pitch-1);
            cols = cuts.origins(1,2)+(0:pitch-1);
            cuts.photo(rows,cols,:) = tile;
            testCase.verifyEmpty(jigsaw_auto.assembly.rectanglePlane(cuts));
        end

        function recoversInteriorJunctionsAndPreservesLockedCuts(testCase)
            % The source label map fixes all physical neighbors regardless
            % of scatter order. Rim-only paths cannot place the center.
            [cuts,key,adjacent,art] = scatteredFaces();
            result = jigsaw_auto.assembly.photoFragments(cuts,[]);
            score = jigsaw_auto.assembly.gradeFragments(result,key);
            testCase.verifyTrue(score.exact);
            testCase.verifyLessThan(score.pixelRMSE,.5);
            testCase.verifyEqual(sortrows(result.pairs),sortrows(adjacent));
            testCase.verifyTrue(all(result.labels(:)>0));

            % A confirmed seam must not trigger new matches or reorient
            % the image. The preview may blend pixels but cannot move IDs.
            upright = jigsaw_auto.assembly.turnFragments(result,score.turns);
            [preview,owners] = jigsaw_auto.assembly.paintFaces(upright,upright.sheetSize,true);
            testCase.verifyEqual(owners,upright.labels);
            testCase.verifySize(preview,size(art));
            testCase.verifyLessThan(sqrt(mean((double(preview(:))-art(:)).^2)),.02);
            testCase.verifyNotEqual(preview,upright.image);
            fixed = upright.pairs(end,:);
            locked = jigsaw_auto.assembly.reconsider(upright,[],fliplr(fixed));
            testCase.verifyEqual(locked.required,fixed);
            testCase.verifyEqual(locked.image,upright.image);
            testCase.verifyEqual(locked.candidates,upright.candidates);
            testCase.verifyEqual(locked.rotation,upright.rotation);
            testCase.verifyError(@()jigsaw_auto.assembly.reconsider(locked,size(locked.pairs,1)), ...
                "jigsaw_auto:Conflict");
        end

        function recoversPaperForegroundUnderUnevenLight(testCase)
            % The renderer knows which source cut supplied each camera pixel.
            % Thresholding brightness alone would also select the shaded paper.
            art=repmat(reshape([.12 .26 .58],1,1,3),128,128);
            [photo,labels]=tabletopPhoto(art,[4 4],213,38,.24,.6,1.79);
            mask=jigsaw_auto.sourceFiles.paperMask(photo);
            overlap=nnz(mask & labels>0)/nnz(mask | labels>0);
            testCase.verifyGreaterThan(overlap,.80);
        end

        function separatesPrintedPiecesFromGrain(testCase)
            art=repmat(reshape([.12 .26 .58],1,1,3),128,128);
            [photo,labels,poses]=tabletopTrial(art,25);
            mask=jigsaw_auto.sourceFiles.detailMask(photo);
            % Require the centers as well as coverage so a flooded table
            % cannot pass simply by enclosing every ground-truth point.
            centers=sub2ind(size(mask),round(poses(:,3)),round(poses(:,2)));
            testCase.verifyTrue(all(mask(centers)));
            overlap=nnz(mask & labels>0)/nnz(mask | labels>0);
            testCase.verifyGreaterThan(overlap,.80);
        end

        function separatesCoresAcrossAShadow(testCase)
            photo=repmat(uint8(210),260,420,3);
            for row=[41 151]
                for column=[41 151 261]
                    photo(row:row+63,column:column+63,:)=repmat( ...
                        reshape(uint8([40 98 185]),1,1,3),64,64);
                end
            end
            photo(69:76,105:150,:)=128;
            mask=jigsaw_auto.sourceFiles.detailMask(photo);
            pieces=jigsaw_auto.pixels.components(mask);
            testCase.verifyEqual(pieces.NumObjects,6);
            testCase.verifyTrue(all(mask([72 182],[72 182 292]),'all'));
        end

        function usesOnlyAnUnambiguousLandscapeCue(testCase)
            sky=repmat(reshape([.4 .7 1],1,1,3),32,64);
            land=repmat(reshape([.4 .6 .2],1,1,3),32,64);
            for turn=0:3
                result=jigsaw_auto.assembly.sceneTurn(rot90([sky;land],turn));
                testCase.verifyEqual(result,mod(-turn,4));
            end
            testCase.verifyEqual(jigsaw_auto.assembly.sceneTurn([sky;sky]),0);
        end

        function restoresConsistentNeighborhoods(testCase)
            board=reshape(1:4:36,3,3);
            distances=8*ones(36);
            piece=ceil((1:36)'/4);
            distances(piece==piece')=inf;
            contacts=jigsaw_auto.assembly.describeJoins(struct('board',board,'matrix',[]));
            pairs=contacts.edges;
            distances(sub2ind([36 36],pairs(:,1),pairs(:,2)))=0;
            distances=min(distances,distances');
            rim=zeros(36,1);
            rim(pairs(:))=8;
            damaged=board;
            damaged([1 5])=damaged([5 1]);
            [~,model] = jigsaw_auto.matching.squareWitness(distances,rim);
            candidate = jigsaw_auto.assembly.fitOccupancy(distances,rim,[],96,[]);
            [~,mate] = min(distances,[],2);
            gain = jigsaw_auto.assembly.frameEnergy(damaged,distances,rim,model) - ...
                jigsaw_auto.assembly.frameEnergy(candidate,distances,rim,model);
            links = jigsaw_auto.assembly.layoutSupport(candidate,mate) - ...
                jigsaw_auto.assembly.layoutSupport(damaged,mate);
            grade=jigsaw_auto.assembly.grade(candidate,board);
            testCase.verifyTrue(grade.exact);
            testCase.verifyGreaterThan(gain,0);
            testCase.verifyGreaterThan(links,0);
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

        function readsStrokeContinuityAcrossPrintedShreds(testCase)
            % Printed digits use a common font, random values and
            % variable spaces between groups. No glyph enters the solver.
            stream=RandStream('mt19937ar','Seed',212);
            font=["111101101101111","010110010010111","111001111100111", ...
                "111001111001111","101101111001001","111100111001111", ...
                "111100111101111","111001001001001","111101111101111","111101111001111"];
            page=ones(180,144);
            for row=6:10:166
                col=4;
                while col<=138
                    glyph=reshape(char(font(randi(stream,10)))=='1',3,5)';
                    page(row+(1:5),col+(1:3))=1-double(glyph);
                    col=col+4+(rand(stream)<.25)*randi(stream,5);
                end
            end
            page([4 43 122],4:140)=.25;
            order=1+mod((0:11)*5,12);
            images=cell(1,12);
            masks=images;
            for k=1:12
                columns=12*(order(k)-1)+(1:12);
                images{k}=rot90(page(:,columns),mod(k,4));
                masks{k}=true(size(images{k}));
            end
            r=jigsaw_auto.assembly.fragments(images,masks);
            key.centers=order*12-5.5+90.5i;
            key.rotation=exp(1i*(1:12)*pi/2);
            key.pitch=88;
            score=jigsaw_auto.assembly.gradeFragments(r,key);
            testCase.verifyTrue(score.exact);
        end

        function checksTwoIndependentPathsInCropCoordinates(testCase)
            centers=[20+30i 40+70i 60+20i];
            % The first two links compose to a quarter turn and a
            % translation of (20,10). A cheaper pose misses that closure.
            links=[1 3 .1 1 0 20 10
                   1 2 .2 0 1 20 0
                   2 3 .2 1 0 10 0
                   1 3 .3 0 1 20 10];
            votes=jigsaw_auto.assembly.triangleSupport(links,centers,[12 12 12]);
            testCase.verifyEqual(votes(1),0);
            testCase.verifyGreaterThan(min(votes(2:4)),0);
            repeated=jigsaw_auto.assembly.triangleSupport([links;links(2,:)],centers,[12 12 12]);
            testCase.verifyEqual(repeated(1:4),votes);
        end

        function preservesStraightSeamWithoutTurningPastItsCorners(testCase)
            % Two adjacent crops have a known 60-pixel translation.
            % Extending the fit around the corners introduces a rotation.
            [x,y]=meshgrid(1:120,1:60);
            art=cat(3,x/120,mod(y,13)/13,mod(y,17)/17);
            tiles={art(:,1:60,:),art(:,61:120,:)};
            links=jigsaw_auto.assembly.fragmentCandidates( ...
                tiles,{true(60),true(60)},1,[true true],[4 6 10],true);
            spin=complex(links(:,4),links(:,5));
            move=complex(links(:,6),links(:,7));
            % Straight segments have parallel normals. Allow one pixel
            % along the edge for the phase of the sampled contour.
            testCase.verifyTrue(any(abs(spin-1)<1e-8 & abs(move-60)<=1));
        end

        function preservesDistinctMeasuredPosesAcrossWindowLengths(testCase)
            masks={true(20,30),true(20,30),true(20,30)};
            original=[1 2 .3 1 0 30 0;1 3 .5 1 0 0 20];
            % A repeated window and a repeated new pose must not receive
            % extra slots. A distinct centroid or angle remains available.
            additional=[1 2 .2 1 0 30.5 0;1 2 .4 1 0 30 4; ...
                        1 2 .6 1 0 30 4.5;1 3 .7 0 1 20 20; ...
                        2 3 .8 1 0 30 0];
            links=jigsaw_auto.assembly.mergeFragmentCandidates(original,additional,masks);
            testCase.verifyEqual(links,[original;additional([2 4 5],:)]);
        end

        function recoversAChainOfRotatedPrintedEdges(testCase)
            stream=RandStream('mt19937ar','Seed',934);
            marks=double(rand(stream,160,13)>.35);
            marks(1:22,:)=1;
            marks(25:30,:)=0;
            order=[6 1 9 2 10 7 4 8 11 5 12 3];
            samples=cell(1,numel(order));
            for k=1:numel(order)
                index=order(k);
                page=[repmat(marks(:,index),1,5) repmat(marks(:,index+1),1,5)];
                samples{k}=rot90(page,2*mod(k,2));
            end
            % The rectified foreground is a fraction of a pixel narrower
            % than the sampling crop. Spacing must retain that fraction.
            spacing=9+(1:12)/14;
            path=jigsaw_auto.assembly.stripEvidence(samples,spacing);
            links=jigsaw_auto.assembly.stripChain(path,zeros(0,2),zeros(0,2));
            chosen=links(1:numel(order)-1,:);
            ids=order(chosen(:,1:2));
            testCase.verifyEqual(abs(diff(ids,1,2)),ones(numel(order)-1,1));
            testCase.verifyEqual(chosen(:,4),(-1).^sum(chosen(:,1:2),2));
            distance=abs(chosen(:,6)+5.5*(chosen(:,4)-1));
            expected=mean(spacing(chosen(:,1:2)),2);
            testCase.verifyEqual(distance,expected,'AbsTol',8*eps(10));
        end

        function recoversFortyPrintedStripsWithExposureVariation(testCase)
            % The known page order defines every adjacent pair. A one-depth
            % edge sample can confuse two similar wave transitions.
            stream=RandStream('mt19937ar','Seed',81);
            n=40;
            widths=8+randi(stream,5,1,n);
            ends=[0 cumsum(widths)];
            [x,y]=meshgrid(1:ends(end),1:176);
            page=.94*ones(size(x));
            for j=1:9
                wave=16*j+3+4*sin(x/(7+5*rand(stream))+rand(stream)*6)+3*cos(x/14+rand(stream)*4);
                page(abs(y-wave)<1.35)=.05+.25*rand(stream);
            end
            page(5:7,8:95)=.16;
            order=randperm(stream,n);
            half=randi(stream,[0 1],1,n);
            samples=cell(1,n);
            for k=1:n
                tile=page(:,ends(order(k))+1:ends(order(k)+1));
                tile=rot90(tile,2*half(k));
                tile=tile*(.85+.15*rand(stream))+.015*randn(stream,size(tile));
                samples{k}=min(1,max(0,tile));
            end
            path=jigsaw_auto.assembly.stripEvidence(samples,widths(order));
            links=jigsaw_auto.assembly.stripChain(path,zeros(0,2),zeros(0,2));
            selected=links(1:n-1,:);
            ids=order(selected(:,1:2));
            testCase.verifyEqual(abs(diff(ids,1,2)),ones(n-1,1));
            testCase.verifyEqual(selected(:,4),(-1).^sum(half(selected(:,1:2)),2));
            % The camera samples the same print at a slightly different
            % subpixel phase. Both observations must preserve all joins.
            observed=cell(1,n);
            for k=1:n
                observed{k}=.8*samples{k}+.2*circshift(samples{k},1,1);
            end
            path=jigsaw_auto.assembly.stripEvidence(observed,widths(order));
            links=jigsaw_auto.assembly.stripChain(path,zeros(0,2),zeros(0,2));
            selected=links(1:n-1,:);
            ids=order(selected(:,1:2));
            testCase.verifyEqual(abs(diff(ids,1,2)),ones(n-1,1));
            testCase.verifyEqual(selected(:,4),(-1).^sum(half(selected(:,1:2)),2));
        end

        function joinsShadedStripsWithoutPrintedBaselines(testCase)
            % Independent exposure changes and a dark crop rim leave only
            % the smooth interior texture to identify each seam.
            stream=RandStream('mt19937ar','Seed',115);
            n=14;
            [x,y]=meshgrid(1:12*n,1:144);
            page=.5+.18*cos(x/6+y/11)+.1*sin(x/13-y/7)+.1*sin(hypot(x-41,y-38)/4);
            order=randperm(stream,n);
            half=randi(stream,[0 1],1,n);
            samples=cell(1,n);
            for k=1:n
                tile=page(:,12*order(k)-11:12*order(k));
                tile(:,[1 end])=0;
                samples{k}=rot90(tile,2*half(k))*(.7+.3*rand(stream));
            end
            path=jigsaw_auto.assembly.stripEvidence(samples,12*ones(1,n));
            links=jigsaw_auto.assembly.stripChain(path,zeros(0,2),zeros(0,2));
            chosen=links(1:n-1,:);
            pieces=chosen(:,1:2);
            % A half-turn of the whole page preserves these signed offsets.
            direction=(-1).^reshape(half(pieces(:,1)),[],1);
            offset=chosen(:,6)+6.5*(chosen(:,4)-1);
            testCase.verifyEqual(direction.*sign(offset),diff(order(pieces),1,2));
            testCase.verifyEqual(chosen(:,4),(-1).^sum(half(pieces),2));
        end

        function refusesToOrderBlankPaper(testCase)
            samples=repmat({ones(140,10)},1,10);
            testCase.verifyEmpty(jigsaw_auto.assembly.stripEvidence(samples,10*ones(1,10)));
            % A smooth white raster supplies neither ink nor a cut trace.
            testCase.verifyError(@() jigsaw_auto.assembly.scanEvidence(samples,10*ones(1,10),{}), ...
                "jigsaw_auto:NoFit");
        end

        function separatesCloselySpacedFullLengthStrips(testCase)
            photo=repmat(uint8(40),210,200,3);
            starts=[15 34 80 119 155];
            for col=starts
                photo(25:180,col+(1:13),:)=218;
            end
            mask=jigsaw_auto.sourceFiles.fragmentMask(photo);
            pieces=jigsaw_auto.pixels.components(mask);
            testCase.verifyEqual(pieces.NumObjects,5);
            testCase.verifyEqual(nnz(mask),5*13*156);
        end

        function measuresSharedLengthOnDarkDesk(testCase)
            photo=repmat(uint8(42),210,200,3);
            for k=1:6
                cols=28*k+(1:10+k);
                photo(21:190,cols,:)=225;
                photo(30:11:180,cols(3:end-2),:)=25;
            end
            folder=testCase.applyFixture(matlab.unittest.fixtures.TemporaryFolderFixture);
            path=string(fullfile(folder.Folder,"strips.png"));
            imwrite(photo,path);
            cuts=jigsaw_auto.sourceFiles.fragments(path);
            testCase.assertNumElements(cuts.masks,6);
            r=jigsaw_auto.assembly.stripPlane(cuts);
            testCase.assertNotEmpty(r);
            testCase.verifyEqual(r.tilt,[0 0],'AbsTol',.5);
            testCase.verifyEqual(numel(unique(r.labels(r.labels>0))),6);
            % A partial strip invalidates the shared page-height cue.
            cuts.masks{1}(1:60,:)=false;
            testCase.verifyEmpty(jigsaw_auto.assembly.stripPlane(cuts));
        end

        function measuresAnObliqueTabBoardFromPixels(testCase)
            [x,y]=meshgrid(linspace(0,1,264),linspace(0,1,176));
            art=cat(3,.4+.55*x,.5+.5*y,.12+.18*x.*y);
            [photo,labels]=tabletopPhoto(art,[2 3],8745,25,.10,.12,2.04,"paper","Tabs",1540,32);
            folder=testCase.applyFixture(matlab.unittest.fixtures.TemporaryFolderFixture);
            path=string(fullfile(folder.Folder,"desk.png"));
            imwrite(photo,path);
            [cuts,rim]=jigsaw_auto.sourceFiles.fragments(path);
            [r,selected]=jigsaw_auto.assembly.photoFragments(cuts,rim);
            testCase.assertNumElements(selected.masks,6);
            ids=zeros(1,6);
            for k=1:6
                [row,col]=find(selected.masks{k});
                pixels=sub2ind(size(labels),row+selected.origins(k,3)-1,col+selected.origins(k,2)-1);
                ids(k)=mode(labels(pixels));
            end
            testCase.verifyEqual(sort(ids),1:6);
            testCase.verifyGreaterThan(min(abs(r.tilt)),5);
            expected=[1 2;1 3;2 4;3 4;3 5;4 6;5 6];
            pairs=sort(ids(r.pairs),2);
            testCase.verifyGreaterThanOrEqual(size(pairs,1),6);
            testCase.verifyTrue(all(ismember(pairs,expected,'rows')));
            testCase.verifyLessThanOrEqual(max(r.image(:)),single(1));
        end

        function placesUnequalShredsWithoutRowOrColumnHints(testCase)
            widths=8+mod(1:24,11);
            ends=cumsum(widths);
            [x,y]=meshgrid(linspace(0,1,sum(widths)),linspace(0,1,96));
            art=cat(3,x,y,x.*y);
            order=1+mod((0:23)*5,24);
            turns=mod(1:24,4);
            images=cell(1,24);
            masks=images;
            for i=1:24
                k=order(i);
                columns=ends(k)-widths(k)+1:ends(k);
                images{i}=rot90(art(:,columns,:),turns(i));
                masks{i}=true(size(images{i},[1 2]));
            end
            result=jigsaw_auto.assembly.fragments(images,masks);
            key.centers=ends(order)-(widths(order)-1)/2+48.5i;
            key.rotation=exp(1i*turns*pi/2);
            key.pitch=88;
            score=jigsaw_auto.assembly.gradeFragments(result,key);
            testCase.verifyEqual(score.correct,24);
            testCase.verifyLessThan(score.pixelRMSE,1e-8);
            testCase.verifyEqual(size(result.pairs,1),23);
        end

        function recoversManyIrregularCutsWithoutGridHints(testCase)
            [x,y]=meshgrid(linspace(0,1,384),linspace(0,1,256));
            result=jigsaw_auto.assembly.challenge(cat(3,x,y,x.*y),[4 6],87,"Torn");
            testCase.verifyEqual(result.score.correct,24);
            testCase.verifyLessThan(result.score.pixelRMSE,1e-8);
        end

        function separatesPrintedFacesJoinedByNeutralShade(testCase)
            folder=testCase.applyFixture(matlab.unittest.fixtures.TemporaryFolderFixture);
            path=fullfile(folder.Folder,'joined.png');
            photo=repmat(uint8(248),320,480,3);
            for row=[49 185]
                for column=[51 181 311]
                    photo(row:row+77,column:column+77,:)=repmat( ...
                        reshape(uint8([40 98 185]),1,1,3),78,78);
                end
            end
            photo(78:92,129:180,:)=192;
            % A pale stripe through one foreshortened face leaves two
            % unequal printed patches. It must not create another piece.
            photo(185:262,311:436,:)=repmat( ...
                reshape(uint8([40 98 185]),1,1,3),78,126);
            photo(185:262,345:351,:)=192;
            imwrite(photo,path);
            detected=jigsaw_auto.sourceFiles.observe(path);
            testCase.verifyEqual(numel(detected.im),6);
            testCase.verifyFalse(detected.sourceMask(85,154));
            testCase.verifyTrue(detected.sourceMask(220,348));
        end

        function gradesNonGridPicturesWithoutSupplyingTheAnswer(testCase)
            [x,y]=meshgrid(linspace(0,1,192),linspace(0,1,128));
            art=cat(3,x,y,x.*y);
            for style=["Tabs","Torn"]
                result=jigsaw_auto.assembly.challenge(art,[2 3],17,style);
                testCase.verifyTrue(result.score.exact);
                testCase.verifyEqual(result.score.correct,6);
                testCase.verifyEqual(sum(cellfun(@nnz,result.masks)),6*result.key.pitch^2);
                testCase.verifyGreaterThan(size(result.pairs,1),5);
                rotated=jigsaw_auto.assembly.turnFragments(result,1);
                score=jigsaw_auto.assembly.gradeFragments(rotated,result.key);
                testCase.verifyTrue(score.exact);
                testCase.verifyEqual(score.pixelRMSE,result.score.pixelRMSE,AbsTol=1e-9);
                rotated.groups(2)=max(rotated.groups)+1;
                score=jigsaw_auto.assembly.gradeFragments(rotated,result.key);
                testCase.verifyFalse(score.exact);
            end
        end

        function keepsAndExcludesIndependentTornCuts(testCase)
            [x,y]=meshgrid(linspace(0,1,192),linspace(0,1,128));
            result=jigsaw_auto.assembly.challenge(cat(3,x,y,x.*y),[2 3],17,"Torn");
            pair=result.pairs(1,:);
            [locked,~]=jigsaw_auto.assembly.reconsider(result,1,pair);
            seam=find(ismember(locked.pairs,pair,'rows'),1);
            testCase.verifyError(@()jigsaw_auto.assembly.reconsider(locked,seam), ...
                "jigsaw_auto:Conflict");
            other=find(~ismember(locked.pairs,pair,'rows'),1);
            [edited,note]=jigsaw_auto.assembly.reconsider(locked,other);
            testCase.verifyTrue(ismember(pair,edited.pairs,'rows'));
            testCase.verifyFalse(ismember(locked.pairs(other,:),edited.pairs,'rows'));
            testCase.verifyTrue(contains(note,"Excluded"));
            testCase.verifyEqual(edited.candidates,result.candidates);
        end

        function handlesScaleAndGlareOnTornArtwork(testCase)
            [x,y]=meshgrid(linspace(0,1,240),linspace(0,1,180));
            [images,masks,key]=jigsaw_auto.assembly.cutArtwork(cat(3,x,y,x.*y),[2 3],17,"Torn");
            [images,masks,key]=fragmentCapture(images,masks,key,117);
            result=jigsaw_auto.assembly.fragments(images,masks);
            score=jigsaw_auto.assembly.gradeFragments(result,key);
            testCase.verifyGreaterThanOrEqual(score.correct,4);
            testCase.verifyEqual(unique(result.labels(result.labels>0)),uint32((1:6)'));
        end

        function restoresThirtyTwoResampledTornPieces(testCase)
            % Independent smooth color fields, arbitrary rotations, scale and
            % glare produce competing cuts without giving the solver a key.
            stream=RandStream('mt19937ar','Seed',49808);
            [x,y]=meshgrid(linspace(0,1,8*88),linspace(0,1,4*88));
            art=zeros([size(x) 3]);
            for channel=1:3
                z=zeros(size(x));
                for f=1:5
                    z=z+(.7^f)*sin((3+5*f)*x+(.5+4*f)*y+rand(stream)*6.28);
                    z=z+(.7^f)*cos((1+6*f)*y-(.5+3*f)*x+rand(stream)*6.28);
                end
                z=z-min(z(:));
                art(:,:,channel)=z/max(z(:));
            end
            art=.5*art+.5*cat(3,x,y,x.*y);
            [images,masks,key]=jigsaw_auto.assembly.cutArtwork(art,[4 8],5727,"Torn");
            [images,masks,key]=fragmentCapture(images,masks,key,6187);
            result=jigsaw_auto.assembly.fragments(images,masks);
            score=jigsaw_auto.assembly.gradeFragments(result,key);
            testCase.verifyTrue(score.exact);
            testCase.verifyEqual(unique(result.labels(result.labels>0)),uint32((1:32)'));
        end

        function keepsUnmatchedPiecesSeparate(testCase)
            result=jigsaw_auto.assembly.fragments({zeros(12),ones(12)},{true(12),true(12)});
            testCase.verifyEmpty(result.pairs);
            testCase.verifyEqual(numel(unique(result.groups)),2);
            testCase.verifyError(@()jigsaw_auto.assembly.reconsider(result,1,[1 2]), ...
                "jigsaw_auto:NoFit");
        end

        function measuresPixelDisplacementEvenWhenCentersPass(testCase)
            result.masks={true(5),true(5),true(5)};
            result.groups=[1 1 1];
            result.scale=[1 1 1];
            result.rotation=[1 1 1];
            result.shift=[0 5 10];
            key.pitch=88;
            key.rotation=result.rotation;
            key.centers=result.shift+3+3i;
            result.shift(3)=13;
            score=jigsaw_auto.assembly.gradeFragments(result,key);
            testCase.verifyTrue(score.exact);
            testCase.verifyEqual(score.pixelRMSE,sqrt(3),AbsTol=1e-10);
        end

        function fillsOnlyShortAcceptedContacts(testCase)
            r.labels=[1 0 2 0 3;1 0 2 0 3;1 0 0 0 2];
            r.groups=[1 1 3];
            r.pairs=[1 2];
            r.masks={true(20),true(20),true(20)};
            r.image=repmat(double(r.labels~=1),1,1,3);
            [pixels,filled]=jigsaw_auto.reconstruction.bridgeGaps(r);
            testCase.verifyEqual(find(filled),[4;5]);
            testCase.verifyEqual(pixels(1,2,:),.5*ones(1,1,3));
            unchanged=repmat(~filled,1,1,3);
            testCase.verifyEqual(pixels(unchanged),r.image(unchanged));
        end

        function keepsCameraTruthSeparateAcrossOrientations(testCase)
            art=repmat(reshape([.12 .26 .58],1,1,3),128,128);
            for index=[1 8]
                [photo,truth]=obliqueTrial(art,index);
                testCase.verifySize(photo,[size(truth.labels) 3]);
                testCase.verifyEqual(unique(truth.labels),(0:6)');
                testCase.verifyEqual(unique(truth.owner), (1:6)');
                testCase.verifyEqual(truth.turn,double(index==8));
                centers=round(truth.poses(:,2:3));
                at=sub2ind(size(truth.labels),centers(:,2),centers(:,1));
                testCase.verifyEqual(truth.labels(at),(1:6)');
                if truth.turn
                    % A rightward camera vector points up after rot90.
                    [~,~,raw]=tabletopPhoto(art,[2 3],truth.seed,truth.angle, ...
                         truth.falloff,truth.gloss,2.04,truth.surface,truth.style,truth.focal);
                    restored=-1i*exp(1i*truth.poses(:,4));
                    testCase.verifyEqual(restored,exp(1i*raw(:,4)),AbsTol=1e-12);
                end
            end
        end

        function usesConsistentNormalsForMirroredCuts(testCase)
            mask = true(27,35);
            mask(1:9,1:14) = false;
            mask(17:21,28:end) = false;
            for face={mask,fliplr(mask),flipud(mask)}
                cut = jigsaw_auto.assembly.cutOutline(face{1});
                twiceArea = sum(imag(conj(cut).*circshift(cut,-1)));
                testCase.verifyGreaterThan(twiceArea,0);
                testCase.verifyNotEqual(cut(1),cut(end));
                testCase.verifyLessThanOrEqual(max(abs(diff([cut cut(1)]))),1);
            end
        end

        function recoversShortContactsAcrossStraightCuts(testCase)
            % Straight sides have no bend landmark. The cropped color
            % ramp distinguishes offsets along the otherwise uniform cut.
            [x,y] = meshgrid(1:32);
            face = cat(3,y/32,x/128,y/64);
            masks = repmat({true(32)},1,3);
            images = {face face face};
            links = jigsaw_auto.assembly.fragmentCandidates( ...
                images,masks,1,true(1,3),[4 6 8],true);
            near = links(links(:,1)==1 & links(:,2)==2,:);
            spin = complex(near(:,4),near(:,5));
            move = complex(near(:,6),near(:,7));
            testCase.verifyTrue(any(abs(spin-1)<.05 & abs(abs(real(move))-32)<1 ...
                & abs(imag(move))<1));
            testCase.verifyEqual(abs(spin),ones(size(spin)),AbsTol=1e-12);
        end

        function anchorsSlidingColumnsToTheCommonFrame(testCase)
            masks = repmat({true(32)},1,4);
            pairs = [1 2;1 3;2 4;3 4];
            centers = repmat(16.5+16.5i,1,4);
            target = [0 32 32i 32+32i];
            % Both vertical joins fit even with the right column low.
            shift = target+[0 1.5i 0 1.5i];
            [spin,move] = jigsaw_auto.assembly.alignSeams(masks,pairs, ...
                ones(1,4),shift,centers,16*ones(1,4),true);
            placed = spin.*centers+move;
            relative = (placed-placed(1))/spin(1);
            testCase.verifyLessThan(max(abs(relative-target)),.5);
        end

        function rechecksTurnOnAnUnconstrainedBranch(testCase)
            masks = repmat({true(25)},1,4);
            images = repmat({zeros(25,25,3,'uint8')},1,4);
            % The cheaper last join leaves an open staircase. Only the
            % other turn fills the frame with the same three neighbors.
            links = [1 2 .1 1 0 25 0;2 3 .1 1 0 0 25; ...
                3 4 .1 1 0 25.1 0;3 4 .2 0 -1 -25 26];
            result = jigsaw_auto.assembly.fragmentLayout(images,masks, ...
                links,zeros(0,2),zeros(0,2),true,true);
            testCase.verifyEqual(result.pairs,links(1:3,1:2));
            testCase.verifyEqual(result.rotation(4)/result.rotation(1),-1i,AbsTol=1e-8);
            testCase.verifyEqual(result.centers(4)-result.centers(1),25i,AbsTol=1e-8);
        end

        function closesLongLoopAcrossUnequalBranches(testCase)
            % Eleven faces on a ring, with no rectangular factorization.
            % Two measured end joins agree against one cheaper bridge.
            n = 11;
            images = repmat({ones(12,12,3)},1,n);
            masks = repmat({true(12)},1,n);
            centers = 20*exp(2i*pi*(0:10)/n)/abs(1-exp(2i*pi/n));
            pairs = [(1:5)' (2:6)';(7:10)' (8:11)';5 8;1 11;6 7];
            delta = reshape(centers(pairs(:,2))-centers(pairs(:,1)),[],1);
            delta(10) = delta(10)-35;
            cost = [.1*ones(9,1);.2;.3;.3];
            links = [pairs cost ones(12,1) zeros(12,1) real(delta) imag(delta)];
            result = jigsaw_auto.assembly.fragmentLayout( ...
                images,masks,links,zeros(0,2),zeros(0,2),true,true);
            testCase.verifyEqual(sortrows(result.pairs),sortrows(pairs([1:9 11 12],:)));
            testCase.verifyEqual(result.centers-result.centers(1), ...
                centers-centers(1),AbsTol=1e-9);
        end

        function exchangesTwoOccupiedBranchPositions(testCase)
            % The two leaves occupy one another's destinations. Moving
            % either alone would collide with the other. Repeated windows
            % on the cheap wrong joins must not outvote two distinct cuts.
            images = repmat({ones(12,12,3)},1,11);
            masks = repmat({true(12)},1,11);
            centers = [0:8 1.5+1i 6.5+1i]*20.5;
            pairs = [(1:8)' (2:9)';7 10;2 11;2 10;3 10;7 11;8 11];
            delta = reshape(centers(pairs(:,2))-centers(pairs(:,1)),[],1);
            delta(9:10) = delta([13 11]);
            cost = [.1*ones(8,1);.2;.2;.3*ones(4,1)];
            links = [pairs cost ones(14,1) zeros(14,1) real(delta) imag(delta)];
            links = links([1:10 9 10 11:14],:);
            result = jigsaw_auto.assembly.fragmentLayout( ...
                images,masks,links,zeros(0,2),zeros(0,2),true,true);
            testCase.verifyEqual(sortrows(result.pairs),sortrows(pairs([1:8 11:14],:)));
            testCase.verifyEqual(result.centers-result.centers(1),centers,AbsTol=1e-8);
        end

        function closesFrameDespiteCheaperFalseJoin(testCase)
            [x,y] = meshgrid(1:96,1:64);
            u = x+3*sin(y/4);
            v = y+3*cos(x/4);
            label = 1+2*(u>32)+2*(u>64)+(v>32);
            pairs = [1 2;1 3;2 4;3 4;3 5;4 6;5 6];
            centers = zeros(1,6);
            masks = cell(1,6);
            for k=1:6
                masks{k} = label==k;
                centers(k) = mean(complex(x(masks{k}),y(masks{k})));
            end
            images = repmat({cat(3,x/96,y/64,(x+y)/160)},1,6);
            radius = sqrt(cellfun(@nnz,masks))/2;
            links = [pairs .1*ones(7,1) ones(7,1) zeros(7,3)];
            % A false translation puts the last piece beside the first.
            links = [1 6 0 1 0 -32 -32;links];
            [spin,offset] = jigsaw_auto.assembly.curvedFrame( ...
                images,masks,centers,radius,links);
            testCase.verifyLessThan(abs(angle(spin(1))),pi/4);
            placed = (spin.*centers+offset-offset(1))/spin(1);
            testCase.verifyLessThan(max(abs(placed-centers)),1.5);
            testCase.verifyLessThan(max(abs(spin/spin(1)-1)),.02);
        end

        function roundsHalfLevelsBeforeByteResampling(testCase)
            pixels = uint8([58 59;59 58]);
            testCase.verifyEqual(jigsaw_auto.pixels.resize(pixels,[2 1]),uint8([59;59]));
            testCase.verifyEqual(jigsaw_auto.pixels.resize(double(pixels),[1 2]),[58.5 58.5]);
        end

        function fitsCurvedSeamsWithoutStretchingThePieces(testCase)
            [x,y] = meshgrid(1:96,1:64);
            u = x+3*sin(y/4);
            v = y+3*cos(x/4);
            label = 1+2*(u>32)+2*(u>64)+(v>32);
            pairs = [1 2;1 3;2 4;3 4;3 5;4 6;5 6];
            centers = zeros(1,6);
            masks = cell(1,6);
            for k=1:6
                masks{k} = label==k;
                centers(k) = mean(complex(x(masks{k}),y(masks{k})));
            end
            % Each face starts about one pixel off with an independent
            % rotation about its own centroid. Remove one common pose.
            initial = exp(1i*[.05 -.04 .06 -.03 -.05 .02]);
            shift = (1-initial).*centers+[1 -1i -.8 1i .8 -.6i];
            radius = sqrt(cellfun(@nnz,masks))/2;
            [spin,offset] = jigsaw_auto.assembly.alignSeams( ...
                masks,pairs,initial,shift,centers,radius);
            testCase.verifyLessThan(abs(angle(spin(1))),pi/4);
            placed = (spin.*centers+offset-offset(1))/spin(1);
            testCase.verifyLessThan(max(abs(placed-centers)),1.5);
            testCase.verifyLessThan(max(abs(spin/spin(1)-1)),.02);
            testCase.verifyEqual(abs(spin),ones(1,6),AbsTol=1e-12);
        end

        function closesBothLoopsAcrossShortWavyCuts(testCase)
            % Six shuffled faces, with oscillating seams shorter than
            % a full side. Only the evaluator knows their source positions.
            pitch = 27;
            [x,y] = meshgrid(1:3*pitch,1:2*pitch);
            art = cat(3,.5+.2*sin(x/4),.5+.2*cos(y/6),.5+.25*sin((x+y)/7));
            u = x+2*sin(y/2)+cos(x/4+y/4);
            v = y+2*sin(x/3)+cos(y/2-x/5);
            label = 1+(v>pitch)+2*(u>pitch)+2*(u>2*pitch);
            order = [4 2 6 1 5 3];
            turns = [1 3 0 2 1 0];
            cuts.frame = [420 630];
            cuts.photo = .9*ones([cuts.frame 3]);
            cuts.shoulders = [];
            centers = zeros(1,6);
            for k=1:6
                [row,col] = find(label==order(k));
                centers(k) = complex(mean(col),mean(row));
                rows = min(row):max(row);
                cols = min(col):max(col);
                cuts.images{k} = rot90(art(rows,cols,:),turns(k));
                cuts.masks{k} = rot90(label(rows,cols)==order(k),turns(k));
                cuts.origins(k,:) = [1 30+190*mod(k-1,3) 30+190*floor((k-1)/3)];
                rows = cuts.origins(k,3)+(0:size(cuts.masks{k},1)-1);
                cols = cuts.origins(k,2)+(0:size(cuts.masks{k},2)-1);
                patch = cuts.images{k};
                patch(repmat(~cuts.masks{k},1,1,3)) = .9;
                cuts.photo(rows,cols,:) = patch;
            end
            result = jigsaw_auto.assembly.photoFragments(cuts,[]);
            key = struct('pitch',pitch,'centers',centers,'rotation',1i.^turns);
            score = jigsaw_auto.assembly.gradeFragments(result,key);
            testCase.verifyTrue(score.exact);
            testCase.verifyLessThan(score.pixelRMSE,.5);
            expected = [1 2;1 3;2 4;3 4;3 5;4 6;5 6];
            testCase.verifyEqual(sortrows(sort(order(result.pairs),2)),expected);
        end

        function restoresTiltedPhotoAndPreservesItsEvidence(testCase)
            [x,y]=meshgrid(linspace(0,1,264),linspace(0,1,176));
            art=cat(3,.4+.55*x,.5+.5*y,.12+.18*x.*y);
            [photo,labels]=captureTrial(art,45);
            folder=testCase.applyFixture(matlab.unittest.fixtures.TemporaryFolderFixture);
            path=string(fullfile(folder.Folder,"cuts.png"));
            imwrite(photo,path);
            [cuts,rim]=jigsaw_auto.sourceFiles.fragments(path);
            [result,selected]=jigsaw_auto.assembly.photoFragments(cuts,rim);
            masks=selected.masks;
            origins=selected.origins;
            frame=selected.frame;
            testCase.assertNumElements(masks,6);
            % Require the vertical axis and less than one degree of
            % error against the rendered angle, including focal approximation.
            testCase.verifyEqual(result.tilt(1),0);
            testCase.verifyLessThan(abs(result.tilt(2)-34),1);
            ids=zeros(1,6);
            for k=1:6
                [y,x]=find(masks{k});
                pixels=sub2ind(frame,y+origins(k,3)-1,x+origins(k,2)-1);
                ids(k)=mode(labels(pixels));
                testCase.verifyTrue(all(result.foreground(pixels)));
            end
            expected=[1 2;1 3;2 4;3 4;3 5;4 6;5 6];
            testCase.verifyEqual(sortrows(sort(ids(result.pairs),2)),expected);
            testCase.verifyGreaterThan(nnz(result.labels)/numel(result.labels),.9);
            for k=1:6
                center=result.centers(k);
                testCase.verifyEqual(double(result.labels(round(imag(center)),round(real(center)))),k);
            end
            rotated=jigsaw_auto.assembly.turnFragments(result,1);
            [locked,~]=jigsaw_auto.assembly.reconsider(rotated,1,result.pairs(1,:));
            testCase.verifyEqual(locked.foreground,result.foreground);
            testCase.verifyEqual(locked.tilt,result.tilt);
            testCase.verifyEqual(locked.turns,1);
        end

        function estimatesCrowdedIrregularCameraFromIndependentShapes(testCase)
            % Randomly placed unequal polygons have no known matching cuts
            % or right angles. A pinhole camera projects their independent
            % sizes and orientations with a shared spatial distortion.
            n=80;
            frame=[900 1200];
            focal=max(frame);
            degrees=28;
            azimuth=-22;
            stream=RandStream('mt19937ar','Seed',42);
            order=randperm(stream,n);
            [column,row]=ind2sub([10 8],order);
            centers=[(column'-5.5)*70 (row'-4.5)*70];
            masks=cell(1,n);
            origins=zeros(n,3);
            rotation=[cosd(azimuth) sind(azimuth);-sind(azimuth) cosd(azimuth)];
            for k=1:n
                theta=(0:4)*2*pi/5+2*pi*rand(stream);
                radius=12+14*rand(stream);
                r=radius*(.7+.6*rand(stream,1,5));
                p=centers(k,:)+[r.*cos(theta);r.*sin(theta)]';
                q=[p(:,1) p(:,2)*cosd(degrees)]./(1-p(:,2)*sind(degrees)/focal);
                q=q*rotation+(fliplr(frame)+1)/2;
                lo=floor(min(q,[],1))-1;
                hi=ceil(max(q,[],1))+1;
                [x,y]=meshgrid(lo(1):hi(1),lo(2):hi(2));
                masks{k}=inpolygon(x,y,q(:,1),q(:,2));
                origins(k,:)=[1 lo];
            end
            existing=[0 0;0 18;0 35];
            [trials,bonus]=jigsaw_auto.assembly.crowdCamera(masks,origins,frame,existing);
            truth=degrees*[-sind(azimuth) cosd(azimuth)];
            [value,index]=max(bonus);
            testCase.verifyTrue(all(ismember(existing,trials,'rows')));
            testCase.verifyGreaterThan(value,0);
            testCase.verifyLessThan(norm(trials(index,:)-truth),5);
        end

        function projectsBothAxesAndRejectsBrokenOutlines(testCase)
            mask=true(32,46);
            art=reshape(1:32*46*3,32,46,3);
            [tiles,parts]=jigsaw_auto.assembly.rectifyCuts({art},{mask},[1 151 57],[128 224],[35 0]);
            [other,rotated]=jigsaw_auto.assembly.rectifyCuts({permute(art,[2 1 3])}, ...
                {mask'},[1 57 151],[224 128],[0 35]);
            testCase.verifyEqual(parts{1},rotated{1}');
            testCase.verifyLessThan(nnz(parts{1}),nnz(mask));
            testCase.verifyEqual(tiles{1},permute(other{1},[2 1 3]));
            [diagonal,part]=jigsaw_auto.assembly.rectifyCuts({art},{mask}, ...
                [1 151 57],[128 224],[16 -23]);
            [other,rotated]=jigsaw_auto.assembly.rectifyCuts({permute(art,[2 1 3])}, ...
                {mask'},[1 57 151],[224 128],[-23 16]);
            testCase.verifyNotEqual(part{1},parts{1});
            testCase.verifyEqual(part{1},rotated{1}');
            testCase.verifyEqual(diagonal{1},permute(other{1},[2 1 3]));
            mask(:,20:24)=false;
            [~,broken]=jigsaw_auto.assembly.rectifyCuts({art},{mask},[1 151 57],[128 224],[35 0]);
            testCase.verifyEmpty(broken);
        end

        function preservesAConnectedThinNeckDuringProjection(testCase)
            % Two broad lobes connected by a one-pixel sloped bridge
            % represent one physical cut. The nearest raster can sever it.
            mask=false(35,55);
            mask(4:15,3:16)=true;
            mask(20:32,39:52)=true;
            for k=16:39
                row=15+round((k-16)*5/23);
                mask(row,k)=true;
                if k>16
                    previous=15+round((k-17)*5/23);
                    mask(previous,k)=true;
                end
            end
            art=repmat(uint8(mask)*180,1,1,3);
            [tiles,parts]=jigsaw_auto.assembly.rectifyCuts({art},{mask},[1 71 77],[128 224],[35 0]);
            testCase.assertNumElements(parts,1);
            regions=jigsaw_auto.pixels.components(parts{1},4);
            testCase.verifyEqual(regions.NumObjects,1);
            testCase.verifyGreaterThan(nnz(parts{1}),nnz(mask));
            testCase.verifyEqual(unique(tiles{1}(repmat(parts{1},1,1,3))),uint8(180));
        end

        function keepsUnresolvedPhotoOutlinesOutsideMeasuredContacts(testCase)
            % A detected region may contain two separated lobes. Keep its
            % observed pixels available for review while fitting the rest.
            face=true(24,32);
            broken=face;
            broken(:,14:19)=false;
            [x,y]=meshgrid(linspace(0,1,32),linspace(0,1,24));
            image=cat(3,x,y,x.*y);
            masks={face face broken};
            images={image image image};
            origins=[1 20 20;1 74 20;1 128 20];
            testCase.verifyError(@()jigsaw_auto.assembly.fragments(images,masks), ...
                "jigsaw_auto:Mask");
            [tiles,parts,matchable]=jigsaw_auto.assembly.rectifyCuts(images,masks,origins, ...
                [128 224],[18 -9],[true true false]);
            testCase.verifyEqual(matchable,[true true false]);
            testCase.verifyEqual(parts{3},broken);
            result=jigsaw_auto.assembly.fragments(tiles,parts,true,matchable);
            testCase.verifyFalse(any(result.candidates(:,1:2)==3,'all'));
            testCase.verifyFalse(any(result.groups(1:2)==result.groups(3)));
            testCase.verifyEqual(result.masks{3},broken);
            testCase.verifyTrue(any(result.labels(:)==3));

            cuts = struct('images',{images},'masks',{masks},'origins',origins, ...
                'frame',[128 224],'shoulders',[]);
            photo = jigsaw_auto.assembly.photoFragments(cuts,[]);
            testCase.verifyFalse(any(photo.candidates(:,1:2)==3,'all'));
            testCase.verifyTrue(any(photo.labels(:)==3));
        end

        function distinguishesRivalTurnsFromWeakLoops(testCase)
            r.pairs=[1 2;1 3;2 3];
            r.groups=[1 1 1];
            r.rotation=[1 1 1];
            r.cost=[1;1;1];
            r.residual=[.8;0;0];
            r.candidates=[1 2 1 -1 0 0 0];
            testCase.verifyEqual(jigsaw_auto.assembly.fragmentReason(r,1),"Another turn fits as well.");
            r.candidates(1,3)=2;
            testCase.verifyEqual(jigsaw_auto.assembly.fragmentReason(r,1),"Loop mismatch. Check cut.");
            r.pairs=r.pairs(1:2,:);
            testCase.verifyEqual(jigsaw_auto.assembly.fragmentReason(r,1),"Single link. Check cut.");
        end

        function extractsSeparatedCutsFromCameraFrame(testCase)
            art=repmat(reshape([.8 .46 .1],1,1,3),128,128);
            [photo,labels]=captureTrial(art,73);
            folder=testCase.applyFixture(matlab.unittest.fixtures.TemporaryFolderFixture);
            path=string(fullfile(folder.Folder,"frame.jpg"));
            imwrite(photo,path,Quality=91);
            cuts=jigsaw_auto.sourceFiles.fragments(path);
            masks=cuts.masks;
            origins=cuts.origins;
            testCase.assertNumElements(masks,6);
            ids=zeros(1,6);
            for k=1:6
                [y,x]=find(masks{k});
                pixels=labels(sub2ind(size(labels),y+origins(k,3)-1,x+origins(k,2)-1));
                ids(k)=mode(pixels);
                coverage=nnz(pixels==ids(k))/max(numel(pixels),nnz(labels==ids(k)));
                testCase.verifyGreaterThan(coverage,.8);
            end
            testCase.verifyEqual(sort(ids),1:6);
        end

        function detectsIndependentPhotoSubjects(testCase)
            art=repmat(reshape([.8 .46 .1],1,1,3),128,128);
            for index=[1 37 73]
                [photo,labels]=captureTrial(art,index);
                mask=jigsaw_auto.sourceFiles.tableMask(photo);
                overlap=nnz(mask & labels>0)/nnz(mask | labels>0);
                testCase.verifyGreaterThan(overlap,.80);
            end
        end

        function registersUnequalTornEdges(testCase)
            [x,y]=meshgrid(1:184,1:122);
            left=x<=78+round(12*sin(y/10)+5*cos(y/4)+3*sin(y/2));
            art=cat(3,x/184,y/122,.3+sin(x/20).*cos(y/10)/5);
            pieces={art(:,1:105,:),rot90(art(:,50:end,:))};
            masks={left(:,1:105),rot90(~left(:,50:end))};
            r=jigsaw_auto.assembly.fragments(pieces,masks);
            testCase.verifyEqual(r.pairs,[1 2]);
            % A one-pixel alignment tolerance over the 122-pixel cut.
            testCase.verifyLessThan(abs(r.rotation(2)-1i)*122,1);
            testCase.verifyLessThan(abs(r.shift(2)-r.shift(1)-185),1);
            testCase.verifyEqual(unique(r.labels(r.labels>0)),uint32([1;2]));
        end

        function registersDifferentSamplingDensities(testCase)
            [x,y]=meshgrid(1:184,1:122);
            left=x<=78+round(12*sin(y/10)+5*cos(y/4)+3*sin(y/2));
            art=cat(3,x/184,y/122,.3+sin(x/20).*cos(y/10)/5);
            other=rot90(art(:,50:end,:));
            mask=rot90(~left(:,50:end));
            dims=round(size(mask)*1.25);
            pieces={art(:,1:105,:),jigsaw_auto.pixels.resize(other,dims,'bilinear')};
            masks={left(:,1:105),jigsaw_auto.pixels.resize(mask,dims,'nearest')};
            result=jigsaw_auto.assembly.fragments(pieces,masks);
            testCase.verifyEqual(result.pairs,[1 2]);
            % The arc-length grid approximates scale. Allow three pixels
            % of accumulated drift over the full resampled contact.
            testCase.verifyLessThan(abs(1.25*result.scale(2)-1)*122,3);
            testCase.verifyLessThan(abs(result.rotation(2)-1i)*122,3);
        end

        function preservesTilesAndExcludesRejectedPair(testCase)
            r=jigsaw_auto.assembly.exampleBoard();
            repeat=jigsaw_auto.assembly.exampleBoard();
            testCase.verifyEqual(repeat.board,r.board);
            [revised,message]=jigsaw_auto.assembly.reconsider(r,1);
            testCase.verifyTrue(contains(message,"joins replaced"));
            testCase.verifyEqual(sort(ceil(revised.board(:)/4)),(1:6)');
            testCase.verifyFalse(ismember(sort(r.pairs(1,:)),sort(revised.pairs,2),'rows'));
            testCase.verifyEqual(revised.matrix,r.matrix);
            testCase.verifyEqual(revised.blocked,sort(r.pairs(1,:)));
        end
    end
end

function [cuts,key] = cutGrid(widths,heights)
% A continuous print with two rows and three columns. Only the
% evaluator sees the order, turn and distance between successive cuts.
xcut = [0 cumsum(widths)];
ycut = [0 cumsum(heights)];
[x,y] = meshgrid(1:xcut(end),1:ycut(end));
art = cat(3,x/xcut(end),y/ycut(end),.5+.3*sin((x+y)/13));
order = [4 2 6 1 5 3];
turns = [1 3 0 2 1 0];
cuts.frame = [150 210];
cuts.photo = .9*ones([cuts.frame 3]);
centers = zeros(1,6);
for k=1:6
    [row,col] = ind2sub([2 3],order(k));
    columns = xcut(col)+(1:widths(col));
    rows = ycut(row)+(1:heights(row));
    tile = rot90(art(rows,columns,:),turns(k));
    cuts.images{k} = tile;
    cuts.masks{k} = true(size(tile,[1 2]));
    centers(k) = complex(mean(columns),mean(rows));
    left = 15+70*mod(k-1,3);
    top = 15+70*floor((k-1)/3);
    cuts.origins(k,:) = [1 left top];
    cuts.photo(top+(0:size(tile,1)-1),left+(0:size(tile,2)-1),:) = tile;
end
key = struct('pitch',median([widths heights]),'centers',centers,'rotation',1i.^turns);
end
