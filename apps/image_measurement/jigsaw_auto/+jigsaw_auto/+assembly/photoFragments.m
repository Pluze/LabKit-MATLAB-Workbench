function result = photoFragments(images,masks,origins,frame,advance)
% Compare a measured free layout with common-plane fits of the same pieces.
if nargin<5
    advance = @(~)[];
end
result = jigsaw_auto.assembly.fragments(images,masks);
result.tilt = [0 0];
if isempty(frame)
    return
end
% Keep the observed mask in camera coordinates, even after an edit or turn.
foreground = false(frame);
for k=1:numel(masks)
    [y,x] = find(masks{k});
    ids = sub2ind(frame,y+origins(k,3)-1,x+origins(k,2)-1);
    foreground(ids) = true;
end
if numel(images)<3
    result.foreground = foreground;
    return
end
best = evidence(result);
% Include oblique views from either side of a landscape or portrait frame.
directions = [0 1;0 -1;1 0;-1 0];
% Half and full steps up to a moderate oblique view. Steeper views
% magnify pixel uncertainty near the far edge of the photograph.
maxTilt = 35;
trials = [0 0;round(maxTilt/2)*directions;maxTilt*directions];
for k=1:size(trials,1)
    advance(k/(size(trials,1)+1));
    tilt = trials(k,:);
    [tiles,parts] = jigsaw_auto.assembly.rectifyCuts(images,masks,origins,frame,tilt);
    if isempty(parts)
        continue
    end
    candidate = jigsaw_auto.assembly.fragments(tiles,parts,true);
    value = evidence(candidate);
    if value>best && numel(unique(candidate.groups))<=numel(unique(result.groups))
        result = candidate;
        result.tilt = tilt;
        best = value;
    end
end
result.foreground = foreground;
result = jigsaw_auto.assembly.levelPhoto(result);
end

function value = evidence(r)
value = sum(1./(1+r.cost+r.residual));
end
