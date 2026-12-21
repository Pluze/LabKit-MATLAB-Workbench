function [cuts,rim] = fragments(paths)
% Transparent cutouts own their outline. Only a single opaque photo has
% shared camera geometry and comparable whole-scene boundary estimates.
cuts.frame = [];
cuts.shoulders = [];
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
        [mask,region] = jigsaw_auto.sourceFiles.fragmentMask(jigsaw_auto.pixels.bytes(rgb));
    else
        mask = alpha>0;
    end
    pieces = extract(rgb,mask,k,false);
    cuts.images = [cuts.images pieces.images];
    cuts.masks = [cuts.masks pieces.masks];
    cuts.origins = [cuts.origins;pieces.origins];
    if isempty(alpha) && isscalar(paths)
        cuts.frame = double(size(rgb,[1 2]));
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
            if numel(candidate.masks)==numel(cuts.masks)
                rim = candidate;
                rim.frame = cuts.frame;
            end
        end
    end
end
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
