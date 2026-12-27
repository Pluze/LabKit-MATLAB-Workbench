function group = observedBodies(image,masks)
% Associate connected regions across exposures of the same photograph.
% Infer the common body scale from compact regions before splitting
% touching objects. Each body finally owns one set of observed pixels.
dims = size(image,[1 2]);
group = [];
pools = cell(size(masks));
for k=1:numel(masks)
    pieces = jigsaw_auto.pixels.components(masks{k});
    pixels = pieces.PixelIdxList;
    sizes = cellfun(@numel,pixels);
    % Ignore sensor flecks and connected housings. A 12-pixel body is
    % already below the sampling pitch for contour comparison.
    ids = pixels(sizes>=150 & sizes<prod(dims)/5);
    pools{k} = reshape(ids,1,[]);
end
[area,moments] = describe([pools{:}],dims);
if numel(area)<8
    return
end
typical = commonArea(area,moments(:,3:4));
islandsByMask = cell(size(pools));
source = cell(size(pools));
last = 0;
for k=1:numel(pools)
    pixels = pools{k};
    if isempty(pixels)
        continue
    end
    cc.PixelIdxList = pixels;
    sizes = cellfun(@numel,pixels);
    [cc,sizes,island] = jigsaw_auto.assembly.splitGroups(cc,sizes,typical,dims);
    keep = sizes>.20*typical & sizes<3*typical;
    island = island(keep);
    island(island>0) = island(island>0)+last;
    last = max([last island]);
    pools{k} = cc.PixelIdxList(keep);
    islandsByMask{k} = island;
    source{k} = repmat(k,1,nnz(keep));
end
parts = [pools{:}];
cluster = [islandsByMask{:}];
channel = [source{:}];
if numel(parts)<8
    return
end
[area,features] = describe(parts,dims);
centers = features(:,1:2);
moments = features(:,3:4);
gradient = contrast(image);
strength = zeros(numel(parts),1);
weak = zeros(numel(parts),1);
perimeter = zeros(numel(parts),1);
for k=1:numel(parts)
    pixels = parts{k};
    [r,c] = ind2sub(dims,pixels);
    crop = false(max(r)-min(r)+3,max(c)-min(c)+3);
    local = sub2ind(size(crop),r-min(r)+2,c-min(c)+2);
    crop(local) = true;
    border = jigsaw_auto.pixels.perimeter(crop);
    values = gradient(pixels(border(local)));
    strength(k) = mean(values);
    weak(k) = mean(values<.5);
    perimeter(k) = numel(values)/sqrt(area(k));
end
expected = projected(area,typical,centers,dims,moments,weak);
% Overlap and projected area agreement on independently thresholded
% masks supply evidence about the location as well as the scale.
count = zeros(size(area));
for k=1:numel(area)
    offset = sum((centers-centers(k,:)).^2,2)/expected(k);
    nearby = offset<.16 & channel(:)~=channel(k);
    change = log(area(nearby)/area(k));
    count(k) = sum(1./(1+(change/.16).^2+offset(nearby)/.065^2));
end
% A typical tab changes the area by a few percent. Tolerate several
% such changes, lowering confidence smoothly on all three measures.
relative = area./expected;
agreement = (log(relative)/.23).^2;
boundary = (max(0,weak-.04)/.25).^2+max(0,perimeter-5.4).^2/2;
loss = log1p(agreement)+log1p(distortion(moments))+1.5*log1p(boundary) ...
    -log1p(strength)-log1p(count);
% Two independently agreeing observations admit a weaker outline.
% Reject a doubled component and a narrow streak even if their edges
% are strong. One occupied body cannot be reused by another mask.
threshold = 1.5+.5*log1p(count);
use = loss<threshold & relative>.43 & relative<2.1 & moments(:,1)<1.58 & weak<.60;
occupied = false(dims);
[~,order] = sort(loss);
ids = zeros(1,numel(parts));
n = 0;
for k=reshape(order,1,[])
    % A one-pixel discrepancy across a single tab is possible. Two
    % candidates sharing more than a seventh of a body are in conflict.
    if use(k) && nnz(occupied(parts{k}))<=area(k)/7
        occupied(parts{k}) = true;
        n = n+1;
        ids(n) = k;
        % Nonmaximum suppression in the local camera metric. The
        % centers of adjacent square bodies lie one pitch apart.
        use(sum((centers-centers(k,:)).^2,2)<.65^2*expected(k)) = false;
    end
end
if n<8
    return
end
ids = ids(1:n);
[~,position] = sort(centers(ids,1));
ids = ids(position);
labels = islands(cluster,centers,expected,ids);
% If the rest of the proposed block was rejected, the cell fits the
% area prior by construction. Require independent support to keep it.
keep = cluster(ids)==0 | labels>0 | reshape(loss(ids)<0,1,[]);
if nnz(keep)<8
    return
end
group.parts = parts(ids(keep));
group.cluster = labels(keep);
if ~all(keep)
    occupied(:) = false;
    for k=ids(keep)
        occupied(parts{k}) = true;
    end
end
group.mask = occupied;
% Keep unassigned ink from every exposure, including small disconnected
% remnants. Optical voting must not claim a bare patch of the table.
residual = false(dims);
for k=1:numel(masks)
    residual = residual | masks{k};
end
group.residual = residual & ~occupied;
end

function labels = islands(cluster,centers,expected,ids)
% The same preassembled block can win different masks in each cell.
% Reconcile a split only when every one of its cells is represented by
% a different selected cell, all within one quarter of a pitch.
labels = zeros(size(ids));
chosen = find(cluster(ids)>0);
for key=unique(cluster(ids(chosen)))
    found = find(cluster==key);
    dx = centers(found,1)-centers(ids(chosen),1).';
    dy = centers(found,2)-centers(ids(chosen),2).';
    [distance,mate] = min(dx.^2+dy.^2,[],2);
    if all(distance<expected(found)/16) && numel(unique(mate))==numel(found)
        slots = chosen(mate);
        if ~any(labels(slots))
            labels(slots) = key;
        end
    end
end
end

function [area,properties] = describe(parts,dims)
area = zeros(numel(parts),1);
properties = zeros(numel(parts),4);
for k=1:numel(parts)
    [r,c] = ind2sub(dims,parts{k});
    area(k) = numel(r);
    x = mean(c);
    y = mean(r);
    z = complex(c-x,r-y);
    moment = mean(abs(z).^2);
    % A unit square has normalized second moment one and no preferred
    % axis. Fused and clipped pieces depart from those two invariants.
    properties(k,:) = [x y 6*moment/area(k) abs(mean(z.^2))/max(1,moment)];
end
end

function value = distortion(m)
% Leave room for an asymmetric tab and moderate foreshortening.
value = (max(0,m(:,1)-1.12)/.16).^2+(max(0,m(:,2)-.26)/.14).^2;
end

function area = commonArea(sizes,moments)
% Equal-width bins in log area give the same relative precision on
% near and far pieces. Weight by linear size to reject small specks.
bins = min(log(sizes)):.075:max(log(sizes));
weight = sqrt(sizes)./(1+distortion(moments));
mass = weight.'*exp(-.5*((log(sizes)-bins)/.30).^2);
[~,best] = max(mass);
area = exp(bins(best));
end

function expected = projected(area,typical,centers,dims,moments,weak)
% Inverse depth is affine on the tabletop. Projected area varies as
% its cube. Fit on well supported regions, downweighting doubled areas.
X = [ones(numel(area),1) (centers-dims([2 1])/2)/max(dims)];
target = (area/typical).^(1/3);
prior = (1-weak).^2./(1+distortion(moments));
predicted = ones(size(area));
scale = .23;
for pass=1:5
    weight = prior./(1+((target-predicted)/scale).^2).^2;
    plane = (X.'*(weight.*X)+diag([1e-7 .01 .01]))\(X.'*(weight.*target));
    predicted = X*plane;
    scale = .09;
end
expected = typical*min(1.48,max(.65,predicted)).^3;
end

function response = contrast(image)
% A valid outline should follow a change in the raw photograph,
% allowing one sample of uncertainty and a measured noise floor.
power = zeros(size(image,[1 2]),'single');
for k=1:3
    channel = single(image(:,:,k));
    dx = conv2(channel,[.5 0 -.5],'same');
    dy = conv2(channel,[.5;0;-.5],'same');
    power = power+dx.^2+dy.^2;
end
noise = max(1.5,jigsaw_auto.assembly.qtl(sqrt(power(1:4:end,1:4:end)/3),.4));
response = log1p(jigsaw_auto.pixels.expand(power,ones(3))/(3*(3*noise)^2));
end
