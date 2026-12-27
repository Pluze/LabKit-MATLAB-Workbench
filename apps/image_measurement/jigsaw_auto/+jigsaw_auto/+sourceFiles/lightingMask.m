function mask = lightingMask(rgb,mask)
% A smooth change of illumination moves table colors along one RGB ray.
% Use the observed border to test that model before correcting shadows.
gray = mean(single(rgb),3);
if min(size(gray))<41
    return
end
rim = single(reshape(rgb([1:6 end-5:end],:,:),[],3));
base = median(rim,1);
direction = base/max(1,mean(base));
residual = single(rgb)-gray.*reshape(direction,1,1,3);
chroma = max(residual,[],3)-min(residual,[],3);
noise = 12; % Byte levels allowed for grain and compression on the rim.
border = chroma([1:6 end-5:end],:);
if median(border(:))>noise
    return
end
% Estimate the slow field over about a fifth of the frame. Refine locally
% using only pixels close to the substrate in both color and intensity.
resolution = 96;
small = jigsaw_auto.pixels.resize(gray,min(1,resolution/max(size(gray))),'bilinear');
field = jigsaw_auto.pixels.middle(small,[21 21],'symmetric');
field = jigsaw_auto.pixels.resize(field,size(gray),'bilinear');
radius = 20; % Enough clearance beyond a small piece to see the table.
average = @(x) movmean(movmean(x,2*radius+1,1),2*radius+1,2);
for pass=1:2
    weights = single(chroma<noise & abs(gray-field)<25);
    field = field+average((gray-field).*weights)./max(average(weights),.1);
end
% Shadows need stronger contrast than glare. Chroma carries independent
% evidence even when the face has the same brightness as the desk.
darkStep = 44;
brightStep = 38;
strength = max(chroma/(1.5*noise),max((field-gray)/darkStep,(gray-field)/brightStep));
candidate = strength>1;
% Restore vertical ink runs on pale, nearly monochrome pages. Require
% a substantial body before promoting a group of strokes to a strip.
if nnz(chroma>2*noise)<.005*numel(gray) && median(gray(:))>160
    candidate = jigsaw_auto.pixels.closeMask(field-gray>35,ones(15,3));
end
candidate = jigsaw_auto.pixels.closeMask(candidate,ones(3));
candidate = jigsaw_auto.pixels.retain(jigsaw_auto.pixels.fill(candidate,'holes'),128);
parts = jigsaw_auto.pixels.components(candidate);
for k=1:parts.NumObjects
    ids = parts.PixelIdxList{k};
    [y,x] = ind2sub(size(gray),ids);
    % Reject the table edge and unsupported fluctuations near threshold.
    if any(x==1 | x==size(gray,2) | y==1 | y==size(gray,1)) || max(strength(ids))<1.4
        candidate(ids) = false;
    end
end
% A smoother silhouette alone cannot justify widening every piece.
% Change segmentation only to resolve a split or a bridge.
original = jigsaw_auto.pixels.components(mask);
proposed = jigsaw_auto.pixels.components(candidate);
[candidate,proposed] = bridgeInk(candidate,proposed);
quality = coherence(original,size(gray));
if proposed.NumObjects~=original.NumObjects && coherence(proposed,size(gray))>quality
    mask = candidate;
    original = proposed;
    quality = coherence(original,size(gray));
end
% A dense cluster can dominate a moving median. Anchor the field to
% border light and average only table-like pixels over a wider span.
if max(original.NumObjects,proposed.NumObjects)<3 || original.NumObjects>=32
    return
end
field = mean(base);
window = 4*radius+1;
for pass=1:3
    weights = single(chroma<noise & abs(gray-field)<3*noise);
    delta = movmean(movmean(weights.*(gray-field),window,1),window,2);
    mass = movmean(movmean(weights,window,1),window,2);
    field = field+delta./max(.1,mass);
end
% A shadow can take roughly a quarter of the local brightness.
% Keep a noise floor on dark surfaces where the contrast is weaker.
threshold = max(1.5*noise,field/4);
strength = max(chroma/(1.5*noise),abs(gray-field)./threshold);
% A wider search is useful on small boards with unreliable outlines.
% A broad reflection on a dark desk may lift brightness several noise
% bands without changing hue. Raise only the intensity floor in that case.
levels = [1 .75 2/3 1.25];
small = original.NumObjects>8 && original.NumObjects<16;
if small
    levels = [levels .5 1.5 2];
end
ordinary = numel(levels);
if small && mean(base)<8*noise
    levels = [levels 1 .75];
end
for step=1:numel(levels)
    level = levels(step);
    if step>ordinary
        strength = max(chroma/(1.5*noise),abs(gray-field)./max(6*noise,threshold));
    end
    dense = jigsaw_auto.pixels.closeMask(strength>level,ones(3));
    dense = jigsaw_auto.pixels.retain(jigsaw_auto.pixels.fill(dense,'holes'),128);
    bodies = jigsaw_auto.pixels.components(dense);
    if bodies.NumObjects<=8
        continue
    end
    for k=1:bodies.NumObjects
        ids = bodies.PixelIdxList{k};
        unsupported = ~any(mask(ids)) && max(chroma(ids))<noise && std(gray(ids))<noise;
        if unsupported || max(strength(ids))<1.4*level
            dense(ids) = false;
        end
    end
    % A diagonal-only contact breaks the four-connected contour walk.
    % Close a one-pixel notch only if the body count is unchanged.
    bodies = jigsaw_auto.pixels.components(dense);
    connected = jigsaw_auto.pixels.components(dense,4);
    if connected.NumObjects>bodies.NumObjects
        joined = jigsaw_auto.pixels.closeMask(dense,ones(5));
        connected = jigsaw_auto.pixels.components(joined,4);
        if connected.NumObjects==bodies.NumObjects
            dense = joined;
        end
    end
    bodies = jigsaw_auto.pixels.components(dense);
    if bodies.NumObjects<=8 || bodies.NumObjects<original.NumObjects
        continue
    end
    score = coherence(bodies,size(gray));
    % Permit a wider search for poor small-board masks only. A five
    % point coherence gain is about one strip on a 20-pixel face.
    sameCount = original.NumObjects==bodies.NumObjects;
    if sameCount && (level<.75 || level>1) && (original.NumObjects>15 || quality>.8)
        continue
    end
    gain = .1;
    if bodies.NumObjects<16
        gain = .05;
    end
    if score>quality+gain*sameCount
        mask = dense;
        original = bodies;
        quality = score;
    end
end
end

function [mask,parts] = bridgeInk(mask,parts)
% A dark rule can cut through a light strip. Only close an interrupted
% page if all resulting bodies have the same long, straight geometry.
if parts.NumObjects<5
    return
end
areas = cellfun(@numel,parts.PixelIdxList);
if min(areas)>=median(areas)/2
    return
end
[~,lengths,widths] = coherence(parts,size(mask));
if median(lengths./widths)<4 || min(lengths)>=median(lengths)/2
    return
end
% The field estimate already closes one pixel on each side. Test
% one more, leaving the other silhouettes exactly as measured.
test = jigsaw_auto.pixels.closeMask(mask,ones(5));
joined = jigsaw_auto.pixels.components(test);
if joined.NumObjects>=parts.NumObjects || joined.NumObjects<4
    return
end
[~,span,breadth] = coherence(joined,size(mask));
if any(span<4*breadth) || min(span)<max(span)/2
    return
end
labels = zeros(size(mask));
for k=1:parts.NumObjects
    labels(parts.PixelIdxList{k}) = k;
end
for k=1:joined.NumObjects
    ids = joined.PixelIdxList{k};
    source = unique(labels(ids));
    source = source(source>0);
    if numel(source)>1
        % Both sections must fit the same width within the two-pixel
        % uncertainty at each edge. Do not bridge two full-length pieces.
        if min(lengths(source))>=median(lengths)/2 || any(abs(widths(source)-breadth(k))>4)
            return
        end
    else
        test(ids) = mask(ids);
    end
end
mask = test;
parts = jigsaw_auto.pixels.components(mask);
end

function [value,lengths,widths] = coherence(parts,frame)
% A filled rectangle has area 12 times the product of its principal
% standard deviations. Bridges inflate the spread, debris splits area.
value = 0;
lengths = zeros(1,parts.NumObjects);
widths = lengths;
if parts.NumObjects<3
    return
end
areas = cellfun(@numel,parts.PixelIdxList);
fill = zeros(size(areas));
for k=1:numel(areas)
    [y,x] = ind2sub(frame,parts.PixelIdxList{k});
    coords = [x-mean(x) y-mean(y)];
    moment = (coords'*coords)/areas(k);
    spread = moment(1,1)*moment(2,2)-moment(1,2)^2;
    % Twelve times each principal variance estimates squared side length.
    trace = moment(1,1)+moment(2,2);
    gap = hypot(moment(1,1)-moment(2,2),2*moment(1,2));
    lengths(k) = sqrt(6*(trace+gap)+1);
    widths(k) = sqrt(6*max(0,trace-gap)+1);
    fill(k) = min(1,areas(k)/(12*sqrt(max(eps,spread))));
end
typical = median(areas);
value = mean(fill)*mean(min(areas,typical)./max(areas,typical));
end
