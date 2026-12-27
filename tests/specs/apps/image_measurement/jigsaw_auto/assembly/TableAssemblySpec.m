classdef TableAssemblySpec < matlab.unittest.TestCase
    methods (Test, TestTags = {'Contract:source','Env:headless'})
        function checksPathsAgainstAllDistinctPieceTurns(testCase)
            [x,y] = meshgrid(1:20);
            cost = cos(x.*y)+sin(x+y);
            rim = (1:20)'/10-1;
            [guided,model] = jigsaw_auto.matching.squareWitness(cost,rim);
            prob = model.probability;
            closure = jigsaw_auto.matching.squarePaths(prob);
            labels = ceil((1:20)/4);
            testCase.verifyEqual(prob(labels==labels.'),zeros(80,1));
            testCase.verifyEqual(guided,guided.',AbsTol=1e-12);
            left = @(k) 4*floor((k-1)/4)+mod(k-2,4)+1;
            right = @(k) 4*floor((k-1)/4)+mod(k,4)+1;
            for pair=[1 7;4 9;18 6].'
                % Traverse from both ends. Exclude intermediate poses
                % using one of the original pieces, even if rotated.
                odds = zeros(1,2);
                for endId=1:2
                    a = pair(endId);
                    b = pair(3-endId);
                    for c=1:20
                        for d=1:20
                            if numel(unique(labels([a b c d])))==4
                                odds(endId) = odds(endId)+prob(left(a),c)* ...
                                    prob(left(c),d)*prob(left(d),right(b));
                            end
                        end
                    end
                end
                at = sub2ind(size(cost),pair(1),pair(2));
                testCase.verifyEqual(closure(at),log1p(20*odds(1)),AbsTol=1e-12);
                testCase.verifyEqual(closure(pair(2),pair(1)),log1p(20*odds(2)),AbsTol=1e-12);
            end
        end

        function samplesAClippedFaceWithinItsRaster(testCase)
            % Two full neighbors set a nine-pixel row height. The clipped
            % face has a smaller raster and its outer rows must stay finite.
            tiles = repmat({zeros(13,13,3)},1,6);
            masks = repmat({true(13)},1,6);
            tiles{1} = repmat((1:7).'/8,1,7,3);
            masks{1} = true(7);
            faces = struct('tiles',{tiles},'masks',{masks},'faceAxis',-1i*ones(6,1), ...
                'width',[3 6;repmat([9 6],5,1)],'matrix',inf(24));
            empty = zeros(0,2);
            result = jigsaw_auto.assembly.faceLayout(faces,empty,empty,empty,[1 5 9;13 17 21]);
            testCase.verifyEqual(result.labels(1:9,1:6),ones(9,6,'uint32'));
            expected = single([1 1 2 3 4 5 6 7 7].'/8);
            testCase.verifyEqual(result.image(1:9,1:6,:),repmat(expected,1,6,3));
        end

        function chargesOnlyOccupiedSquaresAndPhysicalContacts(testCase)
            rim = (1:16).';
            cost = 2*ones(16);
            probability = .25*ones(16);
            model = struct('probability',probability,'temperature',.4);
            % Four directed sides from each corner in clockwise order.
            board = [1 5;9 13];
            outside = sum([1 4 5 6 11 12 14 15]);
            bonus = .2*log1p(16^2*.25^4);
            for k=0:3
                rotated = jigsaw_auto.assembly.turnBoard(board,k);
                score = jigsaw_auto.assembly.frameEnergy(rotated,cost,rim,model);
                testCase.verifyEqual(score,outside+8-bonus,AbsTol=1e-12);
            end
            board(1,2) = 0;
            score = jigsaw_auto.assembly.frameEnergy(board,cost,rim,model);
            testCase.verifyEqual(score,outside-5-6+4);
        end

        function preservesAlignedContactsInRigidSubassemblies(testCase)
            step = [20;20;20;20];
            anchors = [20 20;40 20;40 40;90 80];
            before = [anchors zeros(4,1)];
            before(1,1) = 17;
            [centers,axes,edges] = jigsaw_auto.geometry.alignGroups( ...
                before,repmat(eye(2),1,1,4),step,anchors,[1 1 1 0]);
            testCase.verifyEqual(centers(:,1:2),anchors,AbsTol=1e-10);
            testCase.verifyEqual(axes,repmat(eye(2),1,1,4),AbsTol=1e-10);
            testCase.verifyEqual(edges,[2 8;7 9]);
        end

        function distinguishesAContactFromAnAccidentalBridge(testCase)
            pitch = 64;
            centers = [60 60 0;124 60 0];
            span = [pitch;pitch];
            angle = pi/15;
            frame = [cos(angle) -sin(angle);sin(angle) cos(angle)];
            axes = cat(3,frame,frame*[0 -1;1 0]);
            % The centroids are a perfect pitch apart, but the actual
            % shoulders would miss each other by more than a tab radius.
            [measured,kept,contacts] = jigsaw_auto.geometry.alignGroups( ...
                centers,axes,span,centers(:,1:2),[1 1]);
            testCase.verifyEqual(measured,centers);
            testCase.verifyEqual(kept,axes);
            testCase.verifyEmpty(contacts);
            % A quarter turn of one local basis leaves the seam aligned.
            axes = cat(3,eye(2),[0 -1;1 0]);
            [~,~,contacts] = jigsaw_auto.geometry.alignGroups( ...
                centers,axes,span,centers(:,1:2),[1 1]);
            testCase.verifyEqual(contacts,[2 8]);
        end

        function findsAnExchangeAcrossAnEmptySeat(testCase)
            board = [1 0 5;9 13 17];
            u = jigsaw_auto.assembly.describeJoins(struct('board',board,'matrix',[]));
            cost = 5*ones(20);
            cost(sub2ind(size(cost),u.edges(:,1),u.edges(:,2))) = -5;
            cost = min(cost,cost.');
            displaced = board;
            displaced([3 5]) = [7 0];
            recovered = jigsaw_auto.assembly.polishFrame(displaced,cost,zeros(20,1));
            testCase.verifyEqual(recovered,board);
        end

        function reordersALineWithTwoVacanciesAndWrongTurns(testCase)
            board = [1 5 9 13 17;21 0 25 29 0;33 37 41 45 49];
            ref = jigsaw_auto.assembly.describeJoins(struct('board',board,'matrix',[]));
            cost = 6*ones(52);
            cost(sub2ind(size(cost),ref.edges(:,1),ref.edges(:,2))) = -4;
            cost = min(cost,cost.');
            damaged = board;
            damaged(2,:) = [0 32 22 0 28];
            for turn=0:1
                guess = jigsaw_auto.assembly.turnBoard(damaged,turn);
                expected = jigsaw_auto.assembly.turnBoard(board,turn);
                actual = jigsaw_auto.assembly.refitLines(guess,cost,zeros(52,1));
                testCase.verifyEqual(actual,expected);
            end
        end

        function discountsLightingButNotAMaterialChange(testCase)
            x = (1:480)-240.5;
            ground = repmat(reshape([210 210 210],1,1,3),360,480,1);
            ground(:,241:end,:) = repmat(reshape([154 105 78],1,1,3),360,240,1);
            centers = [56 180;240 240;424 120];
            span = repmat(36,3,1);
            basis = repmat(eye(2),1,1,3);
            plain = jigsaw_auto.matching.printGain(uint8(ground),centers,basis,span);
            testCase.verifyEqual(plain,ones(3,1),AbsTol=.02);
            lit = uint8(ground.*exp(.4*x/480));
            gain = jigsaw_auto.matching.printGain(lit,centers,basis,span);
            expected = exp(.4*(centers(:,1)-240)/480);
            testCase.verifyEqual(gain,expected,AbsTol=.035);
        end

        function usesOnlyComplementaryPrintDirections(testCase)
            pitch = 40;
            [x,y] = meshgrid(1:2*pitch);
            mask = abs(x-40.5)<20 & abs(y-40.5)<20;
            tile = uint8(cat(3,3*x,255-2*x,2*x));
            images = {tile,fliplr(tile),tile};
            masks = {mask,mask,mask};
            cost = jigsaw_auto.matching.printContinuity(images,masks,zeros(12,pitch), ...
                zeros(12,1),ones(12,1));
            testCase.verifyTrue(all(isfinite(cost),'all'));
            testCase.verifyEqual(cost,cost.',AbsTol=1e-10);
            testCase.verifyLessThan(cost(1,5),cost(1,9));
        end

        function validatesAdditionalCentersAgainstThePhotograph(testCase)
            [x,y] = meshgrid(1:360,1:260);
            centers = [60.5 60.5;60.5 180.5;180.5 60.5];
            mask = false(size(x));
            for k=1:size(centers,1)
                mask = mask | (abs(x-centers(k,1))<27 & abs(y-centers(k,2))<27);
            end
            lost = abs(x-180.5)<27 & abs(y-180.5)<27;
            stripe = x>260 & abs(y-153)<3;
            % An isolated square printed on the surrounding housing
            % is just as sharp as the missing body on the work surface.
            marker = abs(x-300.5)<27 & abs(y-60.5)<27;
            image = uint8(28+185*repmat(mask | lost | stripe | marker,1,1,3));
            sheet = struct('mask',mask,'residual',(lost & x<184) | stripe | marker, ...
                'housing',x>250 & y<120);
            geometry = struct('centers',[centers zeros(3,1)], ...
                'transforms',repmat(eye(2),1,1,3),'scale',ones(3,1));
            [found,~,scale] = jigsaw_auto.geometry.opticalFrame(image,sheet,geometry,54);
            testCase.assertSize(found,[4 3]);
            testCase.verifyLessThan(norm(found(4,1:2)-180.5),1);
            testCase.verifyEqual(scale(4),1,AbsTol=.03);
            % The same apparent square abuts a housing edge. Its outer
            % ring can no longer supply four independent background sides.
            radius = max(abs(x-180.5),abs(y-180.5));
            sheet.housing = sheet.housing | (radius>28 & radius<39 & y<163);
            found = jigsaw_auto.geometry.opticalFrame(image,sheet,geometry,54);
            testCase.verifySize(found,[3 3]);
        end

        function fitsThePictureWhenASilhouetteLosesACorner(testCase)
            [x,y] = meshgrid(1:144);
            body = abs(x-72.5)<30 & abs(y-72.5)<30;
            image = uint8(25+155*repmat(body,1,1,3));
            clipped = body & (x+y<174);
            image(55:57,45:100,:) = 240;
            guess = [mean(x(clipped)) mean(y(clipped)) 0];
            sheet = struct('mask',clipped,'residual',[],'housing',[]);
            geometry = struct('centers',guess,'transforms',eye(2),'scale',1);
            [center,basis] = jigsaw_auto.geometry.opticalFrame(image,sheet,geometry,60);
            testCase.verifyLessThan(norm(center(1:2)-72.5),.8);
            testCase.verifyLessThan(norm(basis-eye(2)),.025);
        end

        function keepsTheScanSizeThresholdAfterLookingForFaintInk(testCase)
            folder = testCase.applyFixture(matlab.unittest.fixtures.TemporaryFolderFixture);
            file = fullfile(folder.Folder,"scan.png");
            % The last 16-by-16 spot is visible in the component count,
            % but below 40 percent of an ordinary 26-by-26 body.
            tile = false(42);
            tile(9:34,9:34) = true;
            mask = repmat(tile,8,10);
            for count=[80 79]
                if count==79
                    mask(1:42,1:42) = false;
                    mask(14:29,14:29) = true;
                end
                image = uint8(235-110*repmat(mask,1,1,3));
                imwrite(image,file);
                [~,sheet] = jigsaw_auto.sourceFiles.sheetBodies(file,@(~)[],@(~)[],[],'auto');
                if count==80
                    testCase.assertNumElements(sheet.parts,80);
                    testCase.verifyEqual(sheet.mask,mask);
                    geometry = jigsaw_auto.geometry.sheetGeometry(sheet,26,false);
                    testCase.verifyEqual(geometry.centers(1,:),[21.5 21.5 0]);
                    testCase.verifyEqual(geometry.transforms,repmat(eye(2),1,1,80));
                else
                    testCase.verifyEmpty(sheet);
                end
            end
        end

        function separatesShadowsWithoutBreakingRigidBlocks(testCase)
            mask = false(116,140);
            mask(8:47,9:88) = true;
            mask(64:103,9:48) = true;
            mask(64:103,80:119) = true;
            mask(83:84,49:79) = true;
            regions = jigsaw_auto.pixels.components(mask);
            areas = cellfun(@numel,regions.PixelIdxList);
            [split,areas,group] = jigsaw_auto.assembly.splitGroups(regions,areas,40^2,size(mask));
            testCase.verifyEqual(split.NumObjects,4);
            testCase.verifyEqual(sum(areas),nnz(mask));
            testCase.verifyEqual(nnz(group),2);
            testCase.verifyEqual(sort(vertcat(split.PixelIdxList{group>0})),find(mask & (1:116)'<48));
            testCase.verifyEqual(sort(vertcat(split.PixelIdxList{:})),find(mask));
        end

        function recoversASocketFromThePhotograph(testCase)
            pitch = 64;
            [x,y] = meshgrid(((1:2*pitch)-.5)/pitch-1);
            square = abs(x)<.5 & abs(y)<.5;
            tab = (y+.63).^2+x.^2<.11^2 | (abs(x)<.06 & y>-.64 & y<-.48);
            socket = (y+.37).^2+x.^2<.11^2 | (abs(x)<.06 & y>-.52 & y<-.35);
            masks = repmat({square|tab,square&~socket},1,4);
            image = uint8(35+180*repmat(horzcat(masks{:}),1,1,3));
            masks{2} = square;
            centers = [(64.5:128:size(image,2)).' repmat(64.5,8,1)];
            observed = jigsaw_auto.matching.edgeDirections(image,centers, ...
                repmat(eye(2),1,1,8),repmat(pitch,8,1),masks);
            testCase.verifyGreaterThan(mean(observed.profile(1,21:28)),.08);
            testCase.verifyLessThan(mean(observed.profile(5,21:28)),-.08);
            testCase.verifyLessThan(max(abs(observed.profile(2,:))),.05);
            testCase.verifyGreaterThan(observed.agreement(1,5),observed.agreement(1,9));
        end

        function keepsTheFrontierOptimisticAcrossSharedPoses(testCase)
            % Independently enumerate all common poses. Include the rim,
            % the exposed side of a missing piece and an unknown side.
            for sides=[12 28]
                [x,y] = meshgrid(1:sides);
                cost = sin(x+y)+cos(x.*y);
                rim = -(1:sides)'/sides;
                exposed = rim.^2;
                bound = jigsaw_auto.assembly.nextContact(cost,rim,exposed);
                offers = [cost;exposed.';rim.';zeros(1,sides)];
                exact = inf(size(bound));
                for pose=1:sides
                    left = pose+mod(pose-2,4)-mod(pose-1,4);
                    exact = min(exact,offers(:,pose)+offers(:,left).');
                end
                testCase.verifyLessThanOrEqual(bound,exact);
                if sides==12
                    testCase.verifyEqual(bound,exact);
                end
            end
        end

        function joinsWeakRegionsAndSeparatesNarrowBridges(testCase)
            % Neither view is complete. Two pieces in the top row are
            % connected by a thin ridge in both segmentations.
            [x,y] = meshgrid(1:180);
            full = mod(x-1,60)>=12 & mod(x-1,60)<48 & ...
                mod(y-1,60)>=12 & mod(y-1,60)<48;
            image = uint8(60+140*repmat(full,1,1,3));
            joined = full;
            joined(29:31,48:73) = true;
            a = joined;
            b = joined;
            a(120:end,120:end) = false;
            b(120:end,1:60) = false;
            group = jigsaw_auto.assembly.observedBodies(image,{a b});
            testCase.assertNumElements(group.parts,9);
            centers = sub2ind([180 180],repelem([30 90 150],3),repmat([30 90 150],1,3));
            members = cellfun(@(p) nnz(ismember(centers,p)),group.parts);
            testCase.verifyEqual(members,ones(1,9));
            testCase.verifyEqual(group.cluster,zeros(1,9));
            testCase.verifyEqual(sum(cellfun(@numel,group.parts)),nnz(group.mask));
        end

        function alignsAnInflatedOutlineWithTheOpticalEdge(testCase)
            target = false(64);
            target(16:49,16:49) = true;
            image = uint8(40+180*repmat(target,1,1,3));
            estimate = false(64);
            estimate(14:51,14:51) = true;
            cover = jigsaw_auto.geometry.outlineCoverage(image,estimate,zeros(5,1));
            testCase.verifyLessThan(nnz((cover>=.5)~=target),nnz(estimate~=target)/4);
            testCase.verifyEqual(cover(32,32),1);
            testCase.verifyEqual(cover(1,1),0);
        end

        function respectsLocksWhenASeatIsMissing(testCase)
            board = [1 5 0 9;13 17 21 25;29 33 37 41];
            reference = jigsaw_auto.assembly.describeJoins(struct('board',board,'matrix',[]));
            cost = 4*ones(44);
            cost(sub2ind(size(cost),reference.edges(:,1),reference.edges(:,2))) = -6;
            cost = min(cost,cost.');
            guess = jigsaw_auto.assembly.fitOccupancy(cost,zeros(44,1),[],240,[2 5;5 6]);
            actual = jigsaw_auto.assembly.describeJoins(struct('board',guess,'matrix',[]));
            testCase.verifyEqual(sort(size(guess)),[3 4]);
            testCase.verifyEqual(nnz(~guess),1);
            testCase.verifyEqual(sortrows(sort(actual.edges,2)),sortrows(sort(reference.edges,2)));
        end
    end
end
