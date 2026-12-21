function [result,selected] = photoFragments(cuts,rim,advance)
% Compare color transitions and a region model without mixing their
% contacts. Keep the original camera mask of the winning reconstruction.
if nargin<3
    advance = @(~)[];
end
selected = cuts;
strips = jigsaw_auto.assembly.stripPlane(cuts);
if ~isempty(strips)
    strips.foreground = cameraMask(cuts);
    result = strips;
    return
end
if ~isempty(cuts.shoulders)
    tabs = jigsaw_auto.assembly.tabPlane(cuts,cuts.shoulders);
    if ~isempty(tabs)
        selected = cuts.shoulders;
        tabs.foreground = cameraMask(selected);
        result = jigsaw_auto.assembly.levelPhoto(tabs);
        return
    end
end
if isempty(rim) || numel(rim.masks)~=numel(cuts.masks)
    result = fitPlane(cuts,advance);
    return
end
result = fitPlane(cuts,@(fraction) advance(fraction/2));
advance(.5);
candidate = fitPlane(rim,@(fraction) advance(.5+fraction/2));
if numel(unique(candidate.groups))<=numel(unique(result.groups)) && ...
        evidence(candidate,false)>evidence(result,false)
    result = candidate;
    selected = rim;
end
end

function result = fitPlane(cuts,advance)
images = cuts.images;
masks = cuts.masks;
origins = cuts.origins;
frame = cuts.frame;
if isempty(frame)
    result = jigsaw_auto.assembly.fragments(images,masks);
    result.tilt = [0 0];
    return
end
result = jigsaw_auto.assembly.fragments(images,masks,false);
result.tilt = [0 0];
foreground = cameraMask(cuts);
if numel(images)<3
    result.foreground = foreground;
    return
end
best = evidence(result,true);
% Include oblique views from either side of a landscape or portrait frame.
directions = [0 1;0 -1;1 0;-1 0];
% Half and full steps up to a moderate oblique view. Steeper views
% magnify pixel uncertainty near the far edge of the photograph.
maxTilt = 35;
trials = [0 0;round(maxTilt/2)*directions;maxTilt*directions];
[estimate,oblique] = jigsaw_auto.assembly.estimateTilt(masks,origins,frame);
if any(estimate)
    % Bracket corner localization error by two degrees on either side.
    around = estimate+[-2;0;2]*sign(estimate);
    trials = unique([trials;around(max(abs(around),[],2)<=40,:)],'rows','stable');
end
if any(oblique)
    trials = [trials;oblique];
    % Unequal cuts leave few usable corners. Check a local bracket
    % twice as wide as the corner bracket for a twofold span in
    % equivalent side lengths.
    areas = cellfun(@nnz,masks);
    if max(areas)>4*min(areas)
        nearby = oblique+4*directions;
        trials = [trials;nearby(sum(nearby.^2,2)<=40^2,:)];
    end
end
for k=1:size(trials,1)
    advance(k/(size(trials,1)+1));
    tilt = trials(k,:);
    [tiles,parts] = jigsaw_auto.assembly.rectifyCuts(images,masks,origins,frame,tilt);
    if isempty(parts)
        continue
    end
    candidate = jigsaw_auto.assembly.fragments(tiles,parts,true);
    value = evidence(candidate,true);
    if value>best && numel(unique(candidate.groups))<=numel(unique(result.groups))
        result = candidate;
        result.tilt = tilt;
        best = value;
    end
end
result.foreground = foreground;
result = jigsaw_auto.assembly.levelPhoto(result);
end

function value = evidence(r,requireLoop)
% A plane needs loop evidence. For comparing two outlines on the same
% input, use frame agreement even when a closure is missing.
value = sum(1./(1+r.cost+r.residual));
if all(r.groups==r.groups(1)) && (~requireLoop || size(r.pairs,1)>=numel(r.groups))
    [y,x] = find(jigsaw_auto.pixels.perimeter(r.labels>0));
    value = value+jigsaw_auto.assembly.frameSupport(complex(x,y),nnz(r.labels));
end
end

function foreground = cameraMask(cuts)
masks = cuts.masks;
origins = cuts.origins;
frame = cuts.frame;
% Keep the observed mask in camera coordinates, even after an edit or turn.
foreground = false(frame);
for k=1:numel(masks)
    [y,x] = find(masks{k});
    ids = sub2ind(frame,y+origins(k,3)-1,x+origins(k,2)-1);
    foreground(ids) = true;
end
end
