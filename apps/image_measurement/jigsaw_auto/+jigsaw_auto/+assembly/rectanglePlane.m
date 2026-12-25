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
trials = unique([0 0;axial;oblique],'rows');
% A mean edge residual of three percent is about one pixel on a
% 32-pixel face. Larger deviations need free contour matching.
meanTolerance = .03;
best = meanTolerance;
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
    [center,axis,dims,deviation,oriented] = rectangles(masks);
    if mean(deviation)<best && max(deviation)<2*meanTolerance
        best = mean(deviation);
        plane = struct('images',{images},'masks',{masks},'tilt',tilt, ...
            'center',center,'axis',axis,'dims',dims,'oriented',oriented);
    end
end
if best>=meanTolerance
    return
end
pitch = median(plane.dims(:));
% A single torn corner may bias one fitted side. Use typical scatter
% to select the color model, but never pool a visibly different pitch.
deviation = abs(plane.dims(:)-pitch);
uniform = n>8 && n<16 && median(deviation)<=2;
[distance,normal,depth,lengthError] = edgeCosts(plane,uniform);
% Opposing boundaries each have about one pixel of uncertainty. If
% every side agrees within that band, pool the pitch to avoid adding
% an independent rounding error at each step across a uniform grid.
if max(deviation)<=2
    % Shrink the two-pixel band by at most half a pixel per face.
    % Full replacement can force neighboring masks to overlap.
    depth = depth+(pitch-depth)/4;
end
% Keep other relative poses for manual repair, after the chosen seams.
piece = ceil((1:4*n)'/4);
center = plane.center(piece);
[i,j] = find(piece<piece.');
spin = -normal(i)./normal(j);
for k=1:n
    plane.images{k} = labkit.image.im2double(plane.images{k});
end
% A raster boundary can lie anywhere in the last pixel. If overlap
% destroys a loop, allow a quarter pixel on each facing side and
% halve the weight of length relative to interior color continuity.
bestScore = -inf;
measured = [];
% Compete on the rendered seams, including a second assignment using
% four-piece support when length cannot distinguish the neighbors.
assignments = {distance};
if uniform
    assignments{end+1} = jigsaw_auto.assembly.cornerCosts(distance);
end
if plane.oriented
    assignments{end+1} = distance-.5*lengthError;
end
for k=1:numel(assignments)
    margin = .5*(plane.oriented && k==numel(assignments));
    costs = assignments{k};
    pairs = jigsaw_auto.assembly.boardPairs(costs,sides,zeros(4*n,1));
    offset = center(i)+normal(i).*((depth(i)+depth(j))/2+margin)-spin.*center(j);
    cost = costs(i+4*n*(j-1));
    links = [piece(i) piece(j) cost real(spin) imag(spin) real(offset) imag(offset)];
    chosen = ismember([i j],sort(pairs,2),'rows');
    % Clearance cannot improve an unchanged assignment of facing sides.
    % Keep its measured spacing to avoid accumulating half-pixel shifts.
    if isequal(chosen,measured)
        continue
    end
    primary = sortrows(links(chosen,:),3);
    candidate = jigsaw_auto.assembly.fragmentLayout(plane.images,plane.masks,primary,zeros(0,2),zeros(0,2));
    if all(candidate.groups==candidate.groups(1)) && size(candidate.pairs,1)>=n
        % Compare complete layouts, including the alternate edge lengths,
        % using independent interior texture samples.
        score = jigsaw_auto.assembly.seamSupport(candidate.image,candidate.labels);
        if score<=bestScore
            continue
        end
        bestScore = score;
        measured = chosen;
        result = candidate;
        result.tilt = plane.tilt;
        result.candidates = [primary;sortrows(links(~chosen,:),3)];
        if n<=8
            return
        end
    end
end
end

function [center,axis,dims,residual,oriented] = rectangles(masks)
n = numel(masks);
center = zeros(n,1);
axis = center;
dims = zeros(n,2);
residual = center;
oriented = true;
for k=1:n
    [y,x] = find(masks{k});
    center(k) = complex(mean(x),mean(y));
    z = complex(x,y)-center(k);
    % The fourth moment retains the axes of a square when its principal
    % variances coincide. Elongated rectangles have a reliable long axis.
    fourth = mean(z.^4);
    % A disk has no preferred quarter turn. Require a directional
    % component of at least a tenth of the radial moment before allowing
    % extra clearance. An ideal square contributes about 0.43.
    oriented = oriented && abs(fourth)>=.1*mean(abs(z).^4);
    u = exp(1i*angle(-fourth)/4);
    if abs(mean(z.^2))>.3*mean(abs(z).^2)
        u = exp(1i*angle(mean(z.^2))/2);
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

function [distance,normal,depth,lengthError] = edgeCosts(plane,uniform)
n = numel(plane.images);
normal = reshape((plane.axis.*[1 1i -1 -1i]).',[],1);
depth = reshape([plane.dims plane.dims].',[],1);
span = reshape([fliplr(plane.dims) fliplr(plane.dims)].',[],1);
profiles = zeros(4*n,24,3);
for k=1:n
    image = labkit.image.im2double(plane.images{k});
    rgb = reshape(image,[],3);
    [h,w] = size(plane.masks{k});
    for j=4*k-3:4*k
        % Omit corners. Predict the last interior pixel from samples
        % two and four pixels inside the fitted side to avoid desk bleed.
        p = depth(j)/2-[2;4]+1i*span(j)*linspace(-.4,.4,24);
        z = plane.center(k)+normal(j)*p;
        ids = max(1,min(h,round(imag(z))))+h*(max(1,min(w,round(real(z))))-1);
        profiles(j,:,:) = 1.5*rgb(ids(1,:),:)-.5*rgb(ids(2,:),:);
    end
end
if uniform
    % Retain the full length and brightness evidence for unequal cuts.
    % Exposure shifts contribute a common offset along a whole edge.
    % Retain half the mean signal while preserving all local variation.
    profiles = profiles-.5*mean(profiles,2);
end
a = reshape(profiles,4*n,[]);
b = reshape(flip(profiles,2),4*n,[]);
% Relative length disagreement and RMS color mismatch are dimensionless.
lengthError = abs(log(span./span'));
if uniform
    % A one-pixel uncertainty on each facing side is not evidence of
    % different cut lengths. Penalize only the resolvable remainder.
    lengthError = max(0,lengthError-2./max(span,span.'));
end
distance = sqrt(max(0,sum(a.^2,2)+sum(b.^2,2)'-2*a*b')/size(a,2))+lengthError;
piece = ceil((1:4*n)/4);
distance(piece==piece.') = inf;
end
