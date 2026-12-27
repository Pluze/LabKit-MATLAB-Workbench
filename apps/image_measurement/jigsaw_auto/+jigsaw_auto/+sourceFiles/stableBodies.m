function mask = stableBodies(rgb,mask)
% A change in light can hide one face while exaggerating another. Compare
% connected regions across contrast levels, without choosing a global cut.
if min(size(mask))<32
    return
end
gray = mean(single(rgb),3);
chroma = single(max(rgb,[],3)-min(rgb,[],3));
detail = abs(gray-jigsaw_auto.pixels.box(gray,5));
range = jigsaw_auto.pixels.expand(gray,ones(3))-jigsaw_auto.pixels.shrink(gray,ones(3));
% Limit local contrast to the response of an edge, suppressing smooth ramps.
edge = min(range,2.7*jigsaw_auto.pixels.expand(detail,ones(3)));
% Bracket stable raw edges first. The desk model supplies complementary
% evidence on surfaces where the printed foreground has little contrast.
stops = sqrt(2).^(0:4);
mask = consensus(mask,edge/28,{max(edge,.85*chroma)},round(8*stops),false);
[desk,rim] = jigsaw_auto.sourceFiles.deskContrast(rgb,gray);
edgeNoise = max(3,.35*jigsaw_auto.assembly.qtl(edge(rim),.95));
detail = sqrt(max(desk,(edge/edgeNoise).^2));
grain = sqrt(jigsaw_auto.pixels.box(min(60,desk),3));
mask = consensus(mask,edge/28,{detail,grain},2*stops,false);
mask = jigsaw_auto.sourceFiles.completeFaces(gray,mask);
[peak,gradient] = edgeRidges(gray,rim);
mask = consensus(mask,gradient/2,{peak},[1/sqrt(2) stops],true);
end

function [peak,magnitude] = edgeRidges(gray,rim)
% A blurred cut can be several pixels wide. Keep the maximum along
% the gradient direction (Canny suppression) to follow its center.
smoothed = jigsaw_auto.pixels.box(double(gray),3);
[h,w] = size(smoothed);
dx = (smoothed(:,[2:w w])-smoothed(:,[1 1:w-1]))/2;
dy = (smoothed([2:h h],:)-smoothed([1 1:h-1],:))/2;
magnitude = hypot(dx,dy);
% Separate coherent cuts from desk grain. Estimate the high tail
% from the rim, allowing for skew and a gray level over a diagonal step.
ambient = magnitude(rim);
quartiles = jigsaw_auto.assembly.qtl(ambient,[.25;.5;.75;.99]);
spread = quartiles(3)-quartiles(1);
noise = max([1/sqrt(2) quartiles(4) quartiles(2)+3*spread]);
magnitude = magnitude/noise;
peak = zeros(h,w);
index = find(magnitude>=1/sqrt(2));
[y,x] = ind2sub([h w],index);
scale = max(abs(dx(index)),abs(dy(index)));
u = dx(index)./scale;
v = dy(index)./scale;
left = interp2(magnitude,x-u,y-v,'linear',0);
right = interp2(magnitude,x+u,y+v,'linear',0);
crest = magnitude(index)>=max(left,right);
peak(index(crest)) = magnitude(index(crest));
end

function mask = consensus(mask,edge,signals,levels,thin)
layers = cell(1,1+numel(signals)*numel(levels));
layers{1} = bodies(mask);
layer = 1;
for channel=1:numel(signals)
    for level=levels
        patch = jigsaw_auto.pixels.closeMask(signals{channel}>level,ones(5));
        patch = jigsaw_auto.pixels.fill(patch,'holes');
        if ~thin
            patch = jigsaw_auto.pixels.shrink(patch,ones(3));
        end
        items = bodies(patch);
        if numel(items)>256
            return
        end
        layer = layer+1;
        layers{layer} = items;
    end
end
regions = [layers{:}];
limits = cumsum(cellfun(@numel,layers));
original = limits(1);
n = numel(regions);
area = cellfun(@numel,regions);
overlap = zeros(n);
support = zeros(1,n);
compact = zeros(1,n);
elongation = zeros(1,n);
allowed = true(1,n);
interiors = cell(1,n);
for k=1:n
    ids = regions{k};
    [y,x] = ind2sub(size(mask),ids);
    % Do not interpret a structure truncated by the closing kernel at
    % the image boundary as an additional piece.
    if k>original && (numel(signals)>1 || thin) && (min(x)<=3 || max(x)>size(mask,2)-3 || min(y)<=3 || max(y)>size(mask,1)-3)
        allowed(k) = false;
        continue
    end
    coords = [x-mean(x) y-mean(y)];
    moment = (coords.'*coords)/area(k);
    spread = moment(1,1)*moment(2,2)-moment(1,2)^2;
    % A uniform filled rectangle of any aspect has area 12 sqrt(det M).
    compact(k) = min(1,area(k)/(12*sqrt(max(eps,spread))));
    elongation(k) = (moment(1,1)+moment(2,2))/(2*sqrt(max(eps,spread)));
    w = max(x)-min(x)+1;
    h = max(y)-min(y)+1;
    patch = false(h,w);
    local = y-min(y)+1+h*(x-min(x));
    patch(local) = true;
    boundary = jigsaw_auto.pixels.perimeter(patch);
    if thin && k>original
        inside = conv2(double(patch),ones(3),'same')==9;
        interiors{k} = ids(inside(local));
    end
    % Saturate above a clear transition, so a single high contrast edge
    % cannot compensate for a missing outline on the other sides.
    support(k) = mean(min(1,double(edge(ids(boundary(local))))));
end
% Reuse one label image across layers to bound memory on large photographs.
labels = zeros(size(mask),'uint16');
first = 1;
for last=limits
    for k=first:last
        labels(regions{k}) = k;
    end
    for k=last+1:n
        hits = double(labels(regions{k}));
        hits = hits(hits>0);
        if ~isempty(hits)
            overlap(:,k) = overlap(:,k)+accumarray(hits(:),1,[n 1]);
        end
    end
    labels(:) = 0;
    first = last+1;
end
overlap = overlap+overlap.';
stability = overlap./(area+area.'-overlap);
votes = sum(stability(allowed,:),1);
count = numel(levels)*numel(signals);
repeated = allowed & votes>=1 & compact>.8;
if nnz(repeated)<4
    return
end
if thin
    % A one-pixel ridge is an independent measurement. Count agreement
    % only across its own contrast scales, never with the input mask.
    votes = sum(stability(original+1:end,:),1);
    typical = area(1:original);
    if original<4
        typical = area(repeated);
    end
    ratio = area/median(typical);
    score = compact.^2.*(1+votes/count).*(1+support).*exp(-.5*log(ratio).^2);
    % A complete ridge needs high contrast on four fifths of its edge
    % and a corroborating detection over at least half its area.
    used = ~allowed | ratio<.25 | ratio>4 | compact<.75 | support<.8 | votes<.5;
    used(1:original) = false;
    for k=original+1:n
        hits = find(overlap(1:original,k)>0);
        if isempty(hits)
            continue
        end
        % Never combine two identities. At most a thin rim (a tenth of
        % the measured face) can disagree with a proposed completion.
        % Require at least a third of the face to have been missing.
        used(k) = used(k) || ~isscalar(hits) || overlap(hits,k)<.9*area(hits) ...
            || overlap(hits,k)>=2*area(k)/3;
    end
    score(1:original) = 0;
else
    ratio = area/median(area(repeated));
    confidence = 1+votes/count;
    score = compact.^2.*confidence.*(1+support).*exp(-.25*log(ratio).^2).*ratio.^.25;
    used = ~allowed | ratio<.25 | ratio>3 | ((1:n)>original & votes==0);
    if numel(signals)>1
        % Require persistence across the two calibrated measurements. Weak
        % isolated slivers can be discarded, substantial measured faces stay.
        score = score.*confidence;
        used = ~allowed | ratio<.25 | ratio>3 | votes<1.5 | compact<.75;
        % A sliver is anomalous relative to its companions. Elongation is
        % expected when the photograph contains an entire set of shreds.
        slender = elongation(1:original)>2*median(elongation(1:original));
        used(1:original) = votes(1:original)<1 & (ratio(1:original)<.2 | ratio(1:original)>3 | ...
            compact(1:original)<.72 | slender);
    end
    score(1:original) = 1.5*score(1:original);
    % A competing outline must restore missing area, at a stronger edge if
    % the existing shape is compact. Penalize expansion into a cast shadow.
    for k=original+1:n
        hits = find(overlap(1:original,k)>.5*area(1:original).');
        if isscalar(hits) && (area(k)<=area(hits) || (support(k)<support(hits) && compact(hits)>=.75))
            score(k) = min(score(k),score(hits));
        end
    end
end
% Elongation equals (aspect + its reciprocal)/2. A full set of
% long strips within 10% of a filled rectangle has reliable edges. A thicker
% outline often describes the shadow. Keep the measured widths while
% allowing a previously invisible strip to appear in an empty space.
measured = 1:original;
if original>=4 && all(elongation(measured)>2 & compact(measured)>.9)
    score(measured) = inf;
    used(measured) = false;
end
[~,order] = sort(score,'descend');
selected = false(size(mask));
count = 0;
for k=order
    if ~used(k)
        region = regions{k};
        if thin && k>original && any(mask(region))
            % Only the inner side of the blurred transition is certainly
            % paper. Preserve all observed pixels, including protrusions.
            selected(interiors{k}) = true;
        else
            selected(region) = true;
        end
        used(overlap(:,k)>0) = true;
        count = count+1;
    end
end
if thin
    selected = selected | mask;
end
parts = jigsaw_auto.pixels.components(selected);
if count>=4 && parts.NumObjects==count
    mask = selected;
end
end

function regions = bodies(mask)
cc = jigsaw_auto.pixels.components(mask);
regions = cc.PixelIdxList;
regions = regions(cellfun(@numel,regions)>=64);
end
