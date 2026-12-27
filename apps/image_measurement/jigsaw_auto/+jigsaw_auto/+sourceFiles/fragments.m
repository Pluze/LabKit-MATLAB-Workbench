function [cuts,rim] = fragments(paths)
% Transparent cutouts own their outline. Only a single opaque photo has
% shared camera geometry and comparable whole-scene boundary estimates.
cuts.frame = [];
cuts.shoulders = [];
cuts.stripEdges = {};
cuts.images = {};
cuts.masks = {};
cuts.origins = zeros(0,3);
rim = [];
for k=1:numel(paths)
    [rgb,map,alpha] = imread(paths(k));
    if ~isempty(map)
        rgb = ind2rgb(rgb,map);
    end
    if ismatrix(rgb)
        rgb = repmat(rgb,1,1,3);
    end
    if isempty(alpha)
        pixels = jigsaw_auto.pixels.bytes(rgb);
        if numel(paths)>=4
            [strip,trace] = jigsaw_auto.sourceFiles.pageStrip(pixels);
            if ~isempty(strip)
                cuts.stripEdges{end+1} = trace;
                cuts.images{end+1} = strip;
                cuts.masks{end+1} = true(size(strip,[1 2]));
                cuts.origins(end+1,:) = [k 1 1];
                continue
            end
        end
        if isscalar(paths)
            photo = measuredCuts(pixels,rgb,k);
            if ~isempty(photo)
                cuts = photo;
                return
            end
        end
        [mask,region,paper,onMat] = jigsaw_auto.sourceFiles.fragmentMask(pixels);
        % White paper isolated on a dark surface already supplies a
        % substrate mask. Reclassifying the cast shadow by contrast can
        % make a thin strip wider even when its ink boundary was clear.
        if isscalar(paths) && ~paper && ~onMat
            mask = jigsaw_auto.sourceFiles.lightingMask(pixels,mask);
        end
    else
        mask = alpha>0;
    end
    pieces = extract(rgb,mask,k,false);
    cuts.images = [cuts.images pieces.images];
    cuts.masks = [cuts.masks pieces.masks];
    cuts.origins = [cuts.origins;pieces.origins];
    if isempty(alpha) && isscalar(paths)
        cuts.frame = double(size(rgb,[1 2]));
        cuts.photo = rgb;
        if numel(cuts.masks)>8 && numel(cuts.masks)<16
            cuts = repairNotches(cuts,mask);
        end
        if ~paper && ~onMat && numel(cuts.masks)<32 && ...
                ~jigsaw_auto.sourceFiles.resolvedContours(cuts.masks)
            primary = false(cuts.frame);
            for j=1:numel(cuts.masks)
                primary(indices(cuts,j,cuts.frame)) = true;
            end
            stable = jigsaw_auto.sourceFiles.stableBodies(pixels,primary);
            if ~isequal(stable,primary)
                pieces = extract(rgb,stable,k,false);
                cuts.masks = pieces.masks;
                cuts.images = pieces.images;
                cuts.origins = pieces.origins;
                mask = stable;
            end
        end
        if numel(cuts.masks)>=3
            % A tilted tab may lose a small tip against pale paper.
            % Require a common scale for the substantial faces before
            % considering a second edge measurement.
            areas = cellfun(@nnz,cuts.masks);
            typical = median(areas);
            if nnz(areas<.05*typical)<=1 && all(areas<.05*typical | areas>.4*typical) && max(areas)<2*typical
                [~,tilt] = jigsaw_auto.assembly.estimateTilt(cuts.masks,cuts.origins,cuts.frame);
                if any(tilt)
                    face = jigsaw_auto.sourceFiles.faceEdges(rgb,mask);
                    candidate = extract(rgb,face,k,false);
                    if numel(candidate.masks)==numel(areas)-nnz(areas<.05*typical)
                        % Shoulder measurements are valid only with an
                        % independently verified board, never as a general rim.
                        candidate.frame = cuts.frame;
                        cuts.shoulders = candidate;
                    end
                end
            end
            % A different count can reflect a shadow bridge. Compare only
            % segmentations describing the same number of physical bodies.
            candidate = extract(rgb,region,k,true);
            if sameBodies(cuts,candidate)
                rim = candidate;
                rim.frame = cuts.frame;
            end
        end
    end
end
end

function cuts = repairNotches(cuts,occupied)
% Faint ink can leave a deep channel into a single face. Work in each
% crop separately, never closing a gap between two physical pieces.
% Use the same four-pixel reach as the small-face contact tolerance.
filled = cellfun(@(a) jigsaw_auto.pixels.closeMask(a,ones(9)), ...
    cuts.masks,'UniformOutput',false);
gain = cellfun(@nnz,filled)./cellfun(@nnz,cuts.masks);
% A deep loss on one face supports testing smaller gaps under the
% same light. Ignore changes smaller than a single strip on a 25 px cut.
damaged = any(gain>1.15);
for k=1:numel(cuts.masks)
    part = cuts.masks{k};
    if isempty(jigsaw_auto.assembly.connectedCut(part))
        % Join diagonally touching tips through a common axial neighbor.
        adjacent = conv2(double(part),[0 1 0;1 0 1;0 1 0],'same');
        filled{k} = part | adjacent>=2;
    elseif ~damaged || gain(k)<=1.04
        continue
    end
    % A gap inside a face should reduce its mean squared radius per
    % measured pixel. Growth into a protruding shadow increases it.
    if spread(filled{k})>spread(part)
        continue
    end
    % Keep at least three quarters measured area and all other identities.
    ids = indices(cuts,k,cuts.frame);
    occupied(ids) = false;
    cuts.masks{k} = filled{k};
    pixels = indices(cuts,k,cuts.frame);
    if numel(ids)<.75*numel(pixels) || any(occupied(pixels)) || ...
            isempty(jigsaw_auto.assembly.connectedCut(filled{k}))
        cuts.masks{k} = part;
    end
    occupied(indices(cuts,k,cuts.frame)) = true;
end
end

function value = spread(mask)
[y,x] = find(mask);
value = mean((x-mean(x)).^2+(y-mean(y)).^2)/numel(x);
end

function cuts = extract(rgb,mask,fileIndex,trim)
cc = jigsaw_auto.pixels.components(mask);
pieces = cell(1,cc.NumObjects);
parts = pieces;
offsets = zeros(cc.NumObjects,3);
for i=1:cc.NumObjects
    ids = cc.PixelIdxList{i};
    if numel(ids)<64
        continue
    end
    [y,x] = ind2sub(size(mask),ids);
    rows = min(y):max(y);
    cols = min(x):max(x);
    part = false(numel(rows),numel(cols));
    part(sub2ind(size(part),y-min(y)+1,x-min(x)+1)) = true;
    if trim
        % Suppress a narrow rim from blur or paper thickness only when
        % the eroded region preserves a connected body and 90% of its area.
        inner = jigsaw_auto.pixels.shrink(jigsaw_auto.pixels.surround(part,[2 2]),ones(5));
        inner = inner(3:end-2,3:end-2);
        regions = jigsaw_auto.pixels.components(inner,4);
        if nnz(inner)>=max(64,.9*numel(ids)) && regions.NumObjects==1
            part = inner;
        end
        if isempty(jigsaw_auto.assembly.connectedCut(part))
            continue
        end
    end
    pieces{i} = rgb(rows,cols,:);
    parts{i} = part;
    offsets(i,:) = [fileIndex min(x) min(y)];
end
take = offsets(:,1)>0;
cuts.origins = offsets(take,:);
cuts.images = pieces(take);
cuts.masks = parts(take);
end

function ok = sameBodies(cuts,other)
% A shadow bridge and a detached tip can cancel in the count. Require
% each alternate face to cover a majority of exactly one original face
% and vice versa, with clearance for a one-pixel blurred rim.
ok = numel(cuts.masks)==numel(other.masks);
if ~ok
    return
end
labels = zeros(cuts.frame);
areas = cellfun(@nnz,cuts.masks);
for k=1:numel(areas)
    labels(indices(cuts,k,cuts.frame)) = k;
end
minimumOverlap = .75;
if numel(areas)>8 && numel(areas)<16
    % Competing camera fits can favor a wider shadow rim. Limit the
    % larger face to 1.25 times the shared area before comparing poses.
    minimumOverlap = 1/1.25;
end
for k=1:numel(areas)
    ids = labels(indices(other,k,cuts.frame));
    source = mode(ids);
    if source==0 || nnz(ids==source)<minimumOverlap*max(numel(ids),areas(source))
        ok = false;
        return
    end
end
end

function ids = indices(cuts,k,frame)
[row,col] = find(cuts.masks{k});
ids = sub2ind(frame,row+cuts.origins(k,3)-1,col+cuts.origins(k,2)-1);
end

function cuts = measuredCuts(pixels,rgb,k)
cuts = [];
[h,w] = size(pixels,[1 2]);
if min(h,w)<96
    return
end
step = max(2,ceil(max(h,w)/310));
x = 3:step:w-2;
y = 3:step:h-2;
% Use the colored-field model only where there is a measurable
% chromatic signal. Repeated neutral page marks have their own support.
sample = pixels(y,x,:);
if nnz(max(sample,[],3)-min(sample,[],3)>24)<.01*numel(x)*numel(y)
    return
end
[score,shade] = jigsaw_auto.sourceFiles.cutField(pixels);
parallel = jigsaw_auto.sourceFiles.parallelCuts(pixels,score>2,x,y);
if ~isempty(parallel)
    cuts = extract(rgb,parallel,k,false);
else
    cuts = jigsaw_auto.sourceFiles.repeatedCuts(rgb,score,shade);
end
if ~isempty(cuts)
    cuts.frame = [h w];
    cuts.photo = rgb;
    cuts.stripEdges = {};
    cuts.shoulders = [];
end
end
