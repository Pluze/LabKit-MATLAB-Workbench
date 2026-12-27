function gain = printGain(image,centers,transforms,span)
% Estimate relative exposure from *changes* across the exposed worktop.
% Large jumps and changes in chromaticity are more likely to be changes
% of material. Keep them out of the low-frequency illumination model.
[h,w,~] = size(image);
extent = max(h,w);
n = size(centers,1);
gain = ones(n,1);
samples = min(360,extent);
cols = round(linspace(1,w,min(w,samples)));
rows = round(linspace(1,h,min(h,samples)));
% Exclude one circumscribed pitch and a small margin for shadows.
paper = true(numel(rows),numel(cols));
for k=1:n
    radius = .76*span(k)*sqrt(abs(det(transforms(:,:,k))));
    x = abs(cols-centers(k,1))<=radius;
    y = abs(rows-centers(k,2))<=radius;
    paper(y,x) = false;
end
% Pool enough pixels to average the grain, preserving their locations.
patch = double(image(rows,cols,:));
paper = paper & max(patch,[],3)<252 & sum(patch,3)>60;
smooth = @(a) movmean(movmean(a,9,1),9,2);
smoothed = smooth(patch.*paper);
mass = smooth(double(paper));
valid = false(size(paper));
valid(4:6:end,4:6:end) = true;
valid = valid & mass>.6;
lags = [48 90];
parts = cell(size(lags));
[h2,w2] = size(paper);
index = reshape(1:numel(paper),h2,w2);
% Compare patches roughly one eighth and one quarter of a frame apart.
% These separations are multiples of the six-sample stride.
for k=1:numel(lags)
    lag = lags(k);
    if lag>=min(h2,w2)
        continue
    end
    side = index(:,1:end-lag);
    down = index(1:end-lag,:);
    i = [side(:);down(:)];
    j = [side(:)+lag*h2;down(:)+lag];
    use = valid(i) & valid(j);
    parts{k} = [i(use) j(use)];
end
pairs = vertcat(parts{:});
if size(pairs,1)<16
    return
end
[x,y] = meshgrid((cols-(w+1)/2)/extent,(rows-(h+1)/2)/extent);
field = @(x,y) [x(:) y(:) x(:).^2 x(:).*y(:) y(:).^2];
design = field(x,y);
a = pairs(:,1);
b = pairs(:,2);
delta = design(a,:)-design(b,:);
colors = reshape(smoothed,[],3)./max(.1,mass(:));
light = mean(colors,2);
chroma = colors./max(1,light);
diff = log(light(a)./light(b));
change = mean((chroma(a,:)-chroma(b,:)).^2,2);
% Soften a six percent intensity error or a similar change in RGB
% ratios. Penalize extrapolation from a narrow strip of visible desk.
coef = zeros(5,1);
for pass=1:5
    wgt = 1./(1+change/.055^2+((diff-delta*coef)/.06).^2);
    left = (delta.*wgt).';
    coef = (left*delta+size(delta,1)*.00015*eye(5))\(left*diff);
end
level = field((centers(:,1)-(w+1)/2)/extent,(centers(:,2)-(h+1)/2)/extent)*coef;
% Limit any correction to half a natural log unit either side of the
% median. Exposure is a nuisance parameter for matching only.
gain = exp(.5*tanh((level-median(level))/.5));
end
