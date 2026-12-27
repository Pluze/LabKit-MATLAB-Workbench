function [cc,areas,island] = splitGroups(cc,areas,area,dims)
% Test oversize regions against the common piece pitch. A narrow
% bridge can join two clipped pieces. Larger, regular regions can be
% preassembled blocks. Only the latter share a rigid pose constraint.
island = zeros(size(areas));
candidates = find(areas>1.25*area & areas<32*area);
for index=candidates
    original = cc.PixelIdxList{index};
    [y,x] = ind2sub(dims,original);
    origin = [min(x)-2 min(y)-2];
    mask = false(max(y)-origin(2)+1,max(x)-origin(1)+1);
    mask(sub2ind(size(mask),y-origin(2),x-origin(1))) = true;

    labels = separateCores(mask,area);
    group = 0;
    if ~isempty(labels)
        % Core pixels are ordered by column in the crop.
        [row,column] = find(mask);
        original = sub2ind(dims,row+origin(2),column+origin(1));
    elseif areas(index)>1.70*area
        group = index;
        labels = fitIsland(mask,[x y]-origin,area);
    end
    if isempty(labels)
        continue
    end
    for k=1:max(labels)
        destination = index;
        if k>1
            destination = numel(areas)+1;
        end
        pixels = original(labels==k);
        cc.PixelIdxList{destination} = pixels;
        areas(destination) = numel(pixels);
        island(destination) = group;
    end
end
cc.NumObjects = numel(areas);
end

function labels = separateCores(mask,area)
% A substantial inscribed disk must survive on both sides of a bridge.
% Stop before an ordinary socket can split the body of a single piece.
depth = jigsaw_auto.pixels.distance(~mask);
labels = [];
for radius=[.15 .22 .29]*sqrt(area)
    zones = jigsaw_auto.pixels.coreLabels(depth>radius,.04*area);
    if isempty(zones)
        continue
    end
    sizes = accumarray(zones(mask),1);
    if all(sizes>.38*area & sizes<1.75*area)
        labels = zones(mask);
        return
    end
end
end

function labels = fitIsland(mask,points,area)
labels = [];
% Vote with the outside contour. A tab biases an inertia axis.
[row,column] = find(jigsaw_auto.pixels.perimeter(mask));
rim = [column row]-mean(points);
angles = (0:89)*pi/180;
votes = zeros(size(angles));
for k=1:numel(angles)
    axis = [cos(angles(k)) -sin(angles(k));sin(angles(k)) cos(angles(k))];
    bins = round(rim*axis);
    bins = bins-min(bins)+1;
    votes(k) = sum(accumarray(bins(:,1),1).^2)+sum(accumarray(bins(:,2),1).^2);
end
[~,best] = max(votes);
angle = angles(best);
basis = [cos(angle) -sin(angle);sin(angle) cos(angle)];
aligned = (points-mean(points))*basis;
pitch = sqrt(area);
count = size(points,1)/area;
cells = footprint(aligned,pitch,count,0);
if isempty(cells) && count>=3
    % Stray fibres alter the outside extent. A core eroded by nine
    % percent of a pitch loses that margin at both ends of each axis.
    margin = .09*pitch;
    disk = jigsaw_auto.pixels.footprint('disk',max(2,round(margin)),0);
    [row,column] = find(jigsaw_auto.pixels.shrink(mask,disk));
    if ~isempty(row)
        core = [column row];
        cells = footprint((core-mean(core))*basis,pitch,count,2*margin);
    end
end
if isempty(cells)
    return
end
step = sqrt(size(points,1)/prod(cells));
bins = min(cells,max(1,1+floor(aligned/step+cells/2)));
indices = bins(:,1)+(bins(:,2)-1)*cells(1);
sizes = accumarray(indices,1,[prod(cells) 1]);
if all(sizes>.54*area & sizes<1.68*area)
    labels = indices;
end
end

function cells = footprint(points,pitch,count,margin)
% Trim five percent at each end before extrapolating to the full
% width. Allow roughly one tab of error in the projected cell area.
ordered = sort(points,1);
trim = max(1,round(.05*size(ordered,1)));
span = (ordered(end-trim+1,:)-ordered(trim,:)+1)/.90+margin;
cells = max(1,round(span/pitch));
if prod(cells)<2 || abs(count-prod(cells))>.28*prod(cells) || any(abs(span/pitch-cells)>.55)
    cells = [];
end
end
