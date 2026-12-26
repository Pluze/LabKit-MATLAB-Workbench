function result = rectanglePlane(cuts)
% A rectangular board is identifiable only if the individual faces
% support four straight sides in one camera plane.
result = [];
n = numel(cuts.masks);
sides = 2:floor(sqrt(n));
sides = sides(mod(n,sides)==0);
if isempty(sides) || isempty(cuts.frame)
    return
end
[axial,oblique] = jigsaw_auto.assembly.estimateTilt(cuts.masks,cuts.origins,cuts.frame);
trials = unique([0 0;axial;oblique;areaTilt(cuts)],'rows');
% A mean edge residual of three percent is about one pixel on a
% 32-pixel face. Larger deviations need free contour matching.
meanTolerance = .03;
best = inf;
for k=1:size(trials,1)
    tilt = trials(k,:);
    % At zero tilt keep the native lattice. An even camera frame has
    % a half-pixel center, so resampling can discard an entire rim.
    images = cuts.images;
    masks = cuts.masks;
    if any(tilt)
        [images,masks] = jigsaw_auto.assembly.rectifyCuts( ...
            images,masks,cuts.origins,cuts.frame,tilt);
        if isempty(masks)
            continue
        end
    end
    [center,axis,dims,deviation] = rectangles(masks);
    if mean(deviation)>=meanTolerance || max(deviation)>=2*meanTolerance
        continue
    end
    % Equal squares also constrain perspective through their common pitch.
    % Bound this term so unequal rectangles can still fit their own axes.
    pitch = median(dims(:));
    spread = mean(abs(dims(:)-pitch))/pitch;
    loss = mean(deviation)+min(meanTolerance,spread);
    if loss<best
        best = loss;
        plane = struct('images',{images},'masks',{masks},'tilt',tilt, ...
            'center',center,'axis',axis,'dims',dims);
    end
end
if ~isfinite(best)
    return
end
for k=1:n
    plane.images{k} = labkit.image.im2double(plane.images{k});
end
[distance,normal,depth,uniform] = edgeCosts(plane);
pitch = median(depth);
frameCost = distance;
searchCost = [];
if uniform
    [distance,printed] = lineEvidence(plane,distance);
    if printed
        % Absolute line penalties distinguish crosswise rows even
        % where several blank margins tie for second place.
        frameCost = distance-median(distance(:));
        searchCost = frameCost-.5*(min(frameCost,[],2)+min(frameCost));
    else
        % A seam replaces two exposed sides. Compare its cost with
        % the geometric mean of their runner-up costs. A tied best
        % match contributes no evidence on that side.
        ranked = mink(distance,2,1);
        alternative = log(max(eps,ranked(2,:)));
        frameCost = log(max(eps,distance))-.5*(alternative+alternative.');
        searchCost = frameCost;
    end
end
pairs = jigsaw_auto.assembly.boardPairs(frameCost,sides,zeros(4*n,1),searchCost);
piece = ceil((1:4*n)'/4);
center = plane.center(piece);
[i,j] = find(piece<piece.');
spin = -normal(i)./normal(j);
chosen = ismember([i j],sort(pairs,2),'rows');
delta = normal(i).*((depth(i)+depth(j))/2);
if uniform
    % Each piece has one sampling scale shared by all its neighbors.
    % A clipped corner can shorten either axis. Pool the fitted sides
    % with a floor at the board pitch to limit expansion of eroded masks.
    extent = max(pitch,(mean(plane.dims,2)+max(plane.dims,[],2))/2);
    localPitch = extent(piece);
    spin = spin.*(localPitch(i)./localPitch(j));
    delta = normal(i).*localPitch(i);
end
cost = distance(i+4*n*(j-1));
% Two rasterized boundaries can each occupy half an extra pixel.
% Keep the smallest common pitch that closes a connected loop.
for clearance=0:double(uniform)
    offset = center(i)+delta*(1+clearance/pitch)-spin.*center(j);
    links = [piece(i) piece(j) cost real(spin) imag(spin) real(offset) imag(offset)];
    primary = sortrows(links(chosen,:),3);
    candidate = jigsaw_auto.assembly.fragmentLayout(plane.images,plane.masks,primary,zeros(0,2),zeros(0,2));
    if all(candidate.groups==candidate.groups(1)) && size(candidate.pairs,1)>=n
        result = candidate;
        result.tilt = plane.tilt;
        result.candidates = [primary;sortrows(links(~chosen,:),3)];
        return
    end
end
end

function tilt = areaTilt(cuts)
% The inverse projection has Jacobian proportional to (1+slope*x)^-3.
% For equal faces the cube root of observed area is affine in location.
tilt = [0 0];
n = numel(cuts.masks);
xy = zeros(n,2);
width = zeros(n,1);
for k=1:n
    [y,x] = find(cuts.masks{k});
    xy(k,:) = cuts.origins(k,2:3)-1+[mean(x) mean(y)];
    width(k) = numel(x)^(1/3);
end
xy = (xy-(fliplr(cuts.frame)+1)/2)/max(cuts.frame);
design = xy-mean(xy,1);
gram = design.'*design;
if gram(1,1)*gram(2,2)-gram(1,2)^2<=eps
    return
end
gradient = gram\(design.'*(width-mean(width)));
offset = mean(width)-mean(xy,1)*gradient;
% Stay inside the same camera range as the corner estimator.
angle = atan(norm(gradient)/max(eps,offset))*180/pi;
if angle>=2 && angle<=40
    tilt = angle*gradient.'/norm(gradient);
end
end

function [center,axis,dims,residual] = rectangles(masks)
n = numel(masks);
center = zeros(n,1);
axis = center;
dims = zeros(n,2);
residual = center;

for k=1:n
    [y,x] = find(masks{k});
    center(k) = complex(mean(x),mean(y));
    z = complex(x,y)-center(k);
    % The fourth moment retains the axes of a square when its principal
    % variances coincide. Elongated rectangles have a reliable long axis.
    fourth = mean(z.^4);
    u = exp(1i*angle(-fourth)/4);
    if abs(mean(z.^2))>.3*mean(abs(z).^2)
        u = exp(1i*angle(mean(z.^2))/2);
    elseif abs(fourth)<.1*mean(abs(z).^4)
        % A square contributes about 0.43 of the radial fourth moment.
        % Below a tenth, raster noise can set the angle of a round face.
        residual(k) = inf;
        continue
    end
    axis(k) = u;
    p = z/u;
    % Each pixel contributes its own within-cell variance of 1/12.
    dims(k,:) = sqrt(1+12*mean([real(p) imag(p)].^2));
    [y,x] = find(jigsaw_auto.pixels.perimeter(masks{k}));
    boundary = (complex(x,y)-center(k))/u;
    distance = [abs(real(boundary)) abs(imag(boundary))]+.5;
    residual(k) = mean(abs(max(distance./dims(k,:),[],2)-.5));
end
end

function [distance,normal,depth,uniform] = edgeCosts(plane)
n = numel(plane.images);
normal = reshape((plane.axis.*[1 1i -1 -1i]).',[],1);
depth = reshape([plane.dims plane.dims].',[],1);
span = reshape([fliplr(plane.dims) fliplr(plane.dims)].',[],1);
% Skip the outer raster layer and corner samples. Sample cell centers
% at the typical edge resolution with a sample on the midpoint.
count = max(5,2*floor(median(span)/2)+1);
along = ((1:count)-.5)/count-.5;
outer = zeros(4*n,count,3);
inner = outer;
for k=1:n
    [h,w] = size(plane.masks{k});
    for j=4*k-3:4*k
        p = depth(j)/2-[1.5;2.5]+1i*span(j)*along;
        z = plane.center(k)+normal(j)*p;
        for channel=1:3
            band = interp2(plane.images{k}(:,:,channel),max(1,min(w,real(z))),max(1,min(h,imag(z))),'linear');
            outer(j,:,channel) = band(1,:);
            inner(j,:,channel) = band(2,:);
        end
    end
end
distance = jigsaw_auto.assembly.gradientCosts(outer(:,2:end-1,:),inner(:,2:end-1,:));
% One uncertain pixel per endpoint. When length distinguishes cuts,
% express relative mismatch in units of the typical fractional error.
% The absolute loss limits the effect of a clipped corner.
uncertainty = 2;
uniform = median(abs(span-median(span)))<=uncertainty;
if ~uniform
    distance = sqrt(distance)+median(span)*abs(log(span./span.'))/uncertainty;
end
piece = ceil((1:4*n)/4);
distance(piece==piece.') = inf;
end

function [distance,printed] = lineEvidence(plane,distance)
printed = false;
% Monochrome print has a measurable direction even when two facing
% margins are blank. Compare profiles perpendicular to the text lines.
n = numel(plane.images);
samples = 48;
profiles = zeros(4*n,samples);
for k=1:n
    rgb = plane.images{k};
    chroma = max(rgb,[],3)-min(rgb,[],3);
    % Same neutral-paper criterion as stripPlane, excluding the desk.
    if mean(chroma(plane.masks{k}))>=.025
        return
    end
    % Leave the outer seven percent on each side out of the projection.
    w = linspace(-.43,.43,samples)*sqrt(nnz(plane.masks{k}));
    z = plane.center(k)+plane.axis(k)*(w+1i*w.');
    patch = interp2(mean(rgb,3),real(z),imag(z),'linear',0);
    patch = (patch-mean(patch(:)))/max(eps,std(patch(:)));
    rows = mean(patch,2).';
    columns = mean(patch,1);
    profiles(4*k-3:4*k,:) = [rows;fliplr(columns);fliplr(rows);columns];
end
strength = std(profiles,0,2);
axis = strength(1:4:end)-strength(2:4:end);
% Require a typical directional difference of a quarter of the patch
% contrast. The two opposite sides of each face share an axis.
if median(abs(axis))<.25
    return
end
contrast = reshape([1;-1;1;-1]*axis.',[],1);
profiles = profiles./max(eps,strength);
agreement = profiles*flip(profiles,2).'/(samples-1);
% Five profile units per gradient unit on the printed development set.
% Discount phase evidence unless both sides carry horizontal lines.
printed = true;
profileWeight = 5;
support = max(0,min(contrast,contrast.'));
distance = distance+abs(contrast-contrast.')+profileWeight*support.*(1-agreement);
end
