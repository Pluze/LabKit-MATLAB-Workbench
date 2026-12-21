function result = tabPlane(original,cuts)
% A common pitch can be inferred from opposing shoulders. Do not require
% row counts, board dimensions, order or a reference image.
result = [];
n = numel(cuts.masks);
areas = cellfun(@nnz,cuts.masks);
if n<4 || min(areas)<.5*max(areas)
    return
end
[~,tilt] = jigsaw_auto.assembly.estimateTilt(cuts.masks,cuts.origins,cuts.frame);
if ~any(tilt)
    return
end
% Bracket errors in the direction as well as the magnitude.
[x,y] = meshgrid(-2:2:2);
offsets = [x(:) y(:)];
trials = tilt+offsets;
[~,other] = jigsaw_auto.assembly.estimateTilt(original.masks,original.origins,original.frame);
if any(other) && norm(other-tilt)>2
    trials = [trials;other+offsets];
end
best = -inf;
for k=1:size(trials,1)
    trial = trials(k,:);
    if norm(trial)>40
        continue
    end
    [images,masks] = jigsaw_auto.assembly.rectifyCuts( ...
        cuts.images,cuts.masks,cuts.origins,cuts.frame,trial);
    if isempty(masks)
        continue
    end
    for i=1:n
        images{i} = labkit.image.im2double(images{i});
    end
    [links,quality] = boardLinks(images,masks);
    if quality<.5 || size(links,1)<n
        continue
    end
    candidate = jigsaw_auto.assembly.fragmentLayout(images,masks,links,zeros(0,2),zeros(0,2));
    if size(candidate.pairs,1)<n || any(candidate.groups~=candidate.groups(1))
        continue
    end
    [row,col] = find(jigsaw_auto.pixels.perimeter(candidate.labels>0));
    frame = jigsaw_auto.assembly.frameSupport(complex(col,row),nnz(candidate.labels));
    value = sum(1./(1+candidate.cost+candidate.residual))+frame+n*quality;
    if frame>.25 && value>best
        best = value;
        result = candidate;
        result.tilt = trial;
    end
end
end

function [links,quality] = boardLinks(images,masks)
n = numel(masks);
areas = cellfun(@nnz,masks);
% Tabs exchange area. Allow one percent linear loss for rim trimming.
pitch = 1.01*sqrt(mean(areas));
links = zeros(0,7);
quality = 0;
if min(areas)<.55*pitch^2 || max(areas)>1.55*pitch^2
    return
end
centers = zeros(1,n);
directions = zeros(1,n);
votes = zeros(1,n);
profiles = cell(n,4);
for i = 1:n
    mask = masks{i};
    [y,x] = find(jigsaw_auto.pixels.perimeter(mask));
    [centers(i),directions(i),votes(i)] = fitShoulders(complex(x,y),pitch);
    for side = 1:4
        normal = directions(i)*1i^(side-1);
        profiles{i,side} = faceSample(mask,images{i},centers(i),normal,pitch);
    end
end
quality = mean(votes);
% Four faces per piece give sixteen orientations per unordered pair.
% Ignore near-flat sides. A 2.5% imbalance in the sampled band
% corresponds to less than two percent of a pitch in mean relief.
minBend = .025;
links = zeros(8*n*(n-1),7);
count = 0;
for i = 1:n
    for j = i+1:n
        for u = 1:4
            a = profiles{i,u};
            for v = 1:4
                b = profiles{j,v};
                if a.bend*b.bend>=0 || min(abs([a.bend b.bend]))<minBend
                    continue
                end
                gap = mean(a.mask(:)~=b.opposite(:));
                difference = mean(abs(a.color(:)-b.reverse(:)));
                % A tenth of the band in conflict costs as much as
                % full color disagreement. Prefer complementary cuts.
                cost = 15*gap+1.5*difference;
                direction = directions(i)*1i^(u-1);
                spin = -direction/(directions(j)*1i^(v-1));
                t = centers(i)+pitch*direction-spin*centers(j);
                count = count+1;
                links(count,:) = [i j cost real(spin) imag(spin) real(t) imag(t)];
            end
        end
    end
end
links = sortrows(links(1:count,:),3);
end

function [center,axis,vote] = fitShoulders(z,pitch)
% Use a broader capture radius for centering than for scoring.
capture = .04;
tolerance = .022;
origin = mean(z);
angle = 0;
for step = [3 .5]
    angles = angle+(-15:15)*step;
    units = exp(1i*pi/180*angles);
    p = (z-origin)*conj(units)/pitch;
    % Recover four support lines from the exposed shoulders.
    x = real(p);
    y = imag(p);
    for k = 1:3
        dx = x-.5*sign(x);
        dy = y-.5*sign(y);
        wx = (abs(y)<.5)./(1+(dx/capture).^2);
        wy = (abs(x)<.5)./(1+(dy/capture).^2);
        x = x-sum(wx.*dx)./max(eps,sum(wx));
        y = y-sum(wy.*dy)./max(eps,sum(wy));
    end
    err = abs(max(abs(x),abs(y))-.5);
    [vote,index] = max(mean(1./(1+(err/tolerance).^2)));
    angle = angles(index);
    axis = units(index);
    center = z(1)-pitch*axis*complex(x(1,index),y(1,index));
end
end

function a = faceSample(mask,image,c,d,pitch)
% Leave corners out of the face profile and read color two samples inside.
[u,v] = meshgrid(linspace(-.3,.3,41),linspace(-.43,.43,59));
z = c+pitch*d*(.5+complex(u,v));
[h,w] = size(mask);
x = round(real(z));
y = round(imag(z));
ids = max(1,min(h,y))+h*(max(1,min(w,x))-1);
a.mask = x>=1 & x<=w & y>=1 & y<=h & mask(ids);
a.opposite = ~rot90(a.mask,2);
a.bend = mean(a.mask(:))-.5;
rgb = reshape(image,[],3);
[~,idx] = max(a.mask.*(1:size(u,2)),[],2);
p = ids((1:size(u,1))'+size(u,1)*(max(idx-2,1)-1));
a.color = rgb(p,:);
a.reverse = flipud(a.color);
end
