function [image,labels] = paintFaces(result,frame,blend)
% Compare signed distances to the measured outlines. A deeper color
% sample avoids the mixed printing and desk pixels at a blurred cut.
n = numel(result.tiles);
count = prod(frame);
rank = -inf(count,1);
owner = zeros(count,1);
color = ones(count,3,'single');
if blend
    second = rank;
    other = owner;
    alternate = color;
end
for k=1:n
    mask = result.masks{k};
    depth = jigsaw_auto.pixels.distance(~mask);
    safe = depth>=min(2.5,max(depth(:)));
    [~,nearest] = jigsaw_auto.pixels.distance(safe);
    signed = double(depth)-double(jigsaw_auto.pixels.distance(mask));
    % Transform each sample directly into this piece's rectified raster,
    % including any quarter turns applied since reconstruction.
    origin = (size(mask,1)+1)*(.5+.5i);
    center = result.shift(k)+result.rotation(k)*origin;
    radius = ceil(abs(origin));
    x = max(1,floor(real(center))-radius):min(frame(2),ceil(real(center))+radius);
    y = max(1,floor(imag(center))-radius):min(frame(1),ceil(imag(center))+radius);
    z = (x+1i*y.'-result.shift(k))/result.rotation(k);
    score = interp2(signed,real(z),imag(z),'linear',-inf);
    index = y.'+(x-1)*frame(1);
    % At most four pixels on each side of a missing contact. A preview
    % can also sample across this band to estimate the opposing color.
    if blend
        take = score>second(index) & score>=-8;
    else
        take = score>rank(index) & score>=-4;
    end
    site = index(take);
    site = site(:);
    sample = z(take);
    value = zeros(numel(site),3,'single');
    for channel=1:3
        plane = result.tiles{k}(:,:,channel);
        value(:,channel) = interp2(plane(nearest),real(sample(:)),imag(sample(:)),'linear');
    end
    strength = reshape(score(take),[],1);
    win = strength>rank(site);
    if blend
        next = site(win);
        second(next) = rank(next);
        other(next) = owner(next);
        alternate(next,:) = color(next,:);
        next = site(~win);
        second(next) = strength(~win);
        other(next) = k;
        alternate(next,:) = value(~win,:);
    end
    dest = site(win);
    owner(dest) = k;
    rank(dest) = strength(win);
    color(dest,:) = value(win,:);
end
if blend
    color = balance(result,rank-second,owner,other,color,alternate);
end
image = reshape(color,[frame 3]);
labels = reshape(uint32(owner),frame);
end

function color = balance(result,gap,owner,other,color,alternate)
% Fit a single bounded exposure gain for each face from common seam
% samples. Penalize true texture and hue changes less than flat regions.
n = numel(result.tiles);
pairs = result.pairs;
joined = false(n);
joined(pairs(:,1)+n*(pairs(:,2)-1)) = true;
joined = joined | joined.';
ids = find(other>0);
ids = ids(joined(owner(ids)+n*(other(ids)-1)));
if isempty(ids)
    return
end
a = owner(ids);
b = other(ids);
x = double(color(ids,:));
y = double(alternate(ids,:));
rows = numel(ids);
design = zeros(rows,n);
design((1:rows).'+rows*(a-1)) = mean(x,2);
design((1:rows).'+rows*(b-1)) = -mean(y,2);
support = exp(-.5*(gap(ids)/2).^2);
% A typical side worth of agreement anchors photometric gain to unity.
prior = median(sqrt(cellfun(@nnz,result.masks)));
gain = ones(n,1);
for pass=1:4
    error = x.*gain(a)-y.*gain(b);
    weight = support./(1+mean(error.^2,2)/.065^2);
    gram = (design.*weight).'*design;
    gain = (gram+prior*eye(n))\(prior*ones(n,1));
end
% Limit the preview to one quarter stop and a soft transition extending
% about one optical blur radius on either side of the measured cut.
gain = max(2^(-.25),min(2^.25,gain));
active = owner>0;
color(active,:) = color(active,:).*single(gain(owner(active)));
ratio = single(1./(1+exp(gap(ids)/2.5)));
color(ids,:) = (1-ratio).*color(ids,:)+ratio.*alternate(ids,:).*single(gain(b));
color = min(1,max(0,color));
end
