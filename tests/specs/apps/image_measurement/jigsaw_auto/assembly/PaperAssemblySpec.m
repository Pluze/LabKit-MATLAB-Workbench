classdef PaperAssemblySpec < matlab.unittest.TestCase
    methods (Test, TestTags = {'Contract:source','Env:headless'})
        function alignsTornCutsUnderAllFourRotations(testCase)
            [images,masks,centers,turns] = tornPage();
            result = jigsaw_auto.assembly.fragments(images,masks);
            % One global rotation and translation may change. Independent
            % rotations or accumulated translations must not.
            spin = result.rotation.*turns;
            testCase.verifyEqual(spin,repmat(spin(1),1,numel(masks)));
            [h,w] = cellfun(@size,masks);
            actual = result.rotation.*complex(w+1,h+1)/2+result.shift;
            testCase.verifyEqual(actual-actual(1), ...
                spin(1)*(centers-centers(1)),AbsTol=1e-9);
            testCase.verifyEqual(numel(unique(result.groups)),1);
            % Detached fibres can disappear without displacing the crop.
            retained = cellfun(@nnz,result.masks);
            testCase.verifyGreaterThanOrEqual(retained,.99*cellfun(@nnz,masks));
            testCase.verifyEqual(nnz(result.labels),sum(retained));
        end

        function matchesPrintedMarksAcrossStraightBlades(testCase)
            % Same continuous page on both sides of each cut. No alpha,
            % filenames or row/column hints enter the assembly.
            stream = RandStream('mt19937ar','Seed',42);
            % Correlated random texture crosses each straight seam.
            kernel = [1 4 6 4 1]/16;
            ink = .5+conv2(kernel.',kernel,randn(stream,1280,320),'same');
            tiles = mat2cell(uint8(255*ink),160*ones(1,8),40*ones(1,8));
            order = randperm(stream,64);
            images = tiles(order);
            turns = (-1i).^mod(order,4);
            masks = cell(1,64);
            for k=1:64
                images{k} = rot90(images{k},mod(order(k),4));
                masks{k} = true(size(images{k}));
            end
            result = jigsaw_auto.assembly.fragments(images,masks);
            [row,col] = ind2sub([8 8],order);
            centers = complex(40*col,160*row);
            spin = result.rotation.*turns;
            testCase.verifyEqual(spin,repmat(spin(1),1,numel(masks)));
            testCase.verifyEqual(result.centers-result.centers(1), ...
                spin(1)*(centers-centers(1)),AbsTol=1e-9);
            testCase.verifyEqual(numel(unique(result.groups)),1);
        end

        function rejectsIndistinguishableRims(testCase)
            repeated = true(84,16);
            repeated(2:3:end,1) = false;
            masks = repmat({repeated},1,64);
            testCase.verifyEmpty(jigsaw_auto.assembly.paperRims(masks));
            images = repmat({zeros(84,16,'uint8')},1,64);
            testCase.verifyError(@()jigsaw_auto.assembly.fragments(images,masks),"jigsaw_auto:NoFit");
        end

        function requiresIndependentPathsAroundACut(testCase)
            % Four equal faces occupy the corners of a known square.
            % A one-pixel closure error must remove their mutual support.
            extent = (10+10i)*ones(4,1);
            links = [1 2 1 1 0 10 0
                     2 3 1 1 0 0 10
                     3 4 1 1 0 -10 0
                     1 4 1 1 0 0 10];
            testCase.verifyTrue(all(jigsaw_auto.assembly.paperLoops(links,extent)));
            links(4,7) = 11;
            testCase.verifyFalse(any(jigsaw_auto.assembly.paperLoops(links,extent)));
            % The same intermediate piece cannot be placed on both
            % sides of a diagonal to corroborate a second path.
            links(3:4,:) = [1 2 1 1 0 0 10
                            2 3 1 1 0 10 0];
            testCase.verifyFalse(any(jigsaw_auto.assembly.paperLoops(links,extent)));
        end

        function needsOneClaimOnAnExposedCut(testCase)
            labels = ones(80,80);
            labels(41:end,:) = 2;
            labels(:,41:end) = labels(:,41:end)+2;
            mask = true(18,11);
            mask(1:6,1:5) = false;
            window = false(size(labels));
            window(32:49,36:46) = mask;
            labels(window) = 0;
            r = struct('labels',labels,'groups',[1 1 1 1 5], ...
                'rotation',ones(1,5),'shift',zeros(1,5));
            r.masks{5} = rot90(mask);
            edges = jigsaw_auto.assembly.exposedCuts(r);
            testCase.verifyEqual(edges(:,1:2),[(1:4).' 5*ones(4,1)]);
            testCase.verifyEqual(edges(:,4:5),repmat([0 1],4,1));
            % Identical loose pieces have no defensible identity.
            r.groups(6) = 6;
            r.rotation(6) = 1;
            r.shift(6) = 0;
            r.masks{6} = mask;
            testCase.verifyEmpty(jigsaw_auto.assembly.exposedCuts(r));
            % Split the same L into two already joined cuts. The lower
            % rectangle alone has two orientations. The complete footprint
            % has just one possible pose and must keep its internal offset.
            r.groups(6) = 5;
            r.masks{5} = mask(1:9,:);
            r.masks{6} = mask(10:18,:);
            r.shift(6) = 9i;
            edges = jigsaw_auto.assembly.exposedCuts(r);
            testCase.verifyEqual(edges(:,1:2),[1 5;2 6;3 5;4 6]);
            testCase.verifyEqual(edges(:,6:7),[35 31;35 40;35 31;35 40]);

        end
    end
end

function [images,masks,centers,turns] = tornPage()
% Stagger transverse knives so long sides cross row boundaries. The
% only identifying observation on this blank page is the cut geometry.
stream = RandStream('mt19937ar','Seed',41);
height = 112;
width = 20;
count = 8;
edges = repmat(0:width:count*width,count*height,1);
edges(:,2:end-1) = edges(:,2:end-1)+randi(stream,5,count*height,count-1)-3;
order = randperm(stream,count^2);
images = cell(1,count^2);
masks = images;
centers = zeros(1,count^2);
turns = zeros(1,count^2);
for k=1:count^2
    [row,col] = ind2sub([count count],order(k));
    limits = 0:height:count*height;
    limits(2:end-1) = limits(2:end-1)+height/4*(-1)^col;
    rows = (limits(row)+1:limits(row+1)).';
    left = edges(rows,col);
    right = edges(rows,col+1);
    cols = min(left)+1:max(right);
    mask = cols>left & cols<=right;
    mask = mask & ~(jigsaw_auto.pixels.perimeter(mask) & rand(stream,size(mask))<.04);
    centers(k) = complex(mean(cols),mean(rows));
    turns(k) = (-1i)^mod(k,4);
    masks{k} = rot90(mask,mod(k,4));
    images{k} = zeros(size(masks{k}),'uint8');
end
end
