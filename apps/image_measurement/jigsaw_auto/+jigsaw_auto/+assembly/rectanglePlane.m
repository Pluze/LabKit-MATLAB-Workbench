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
    [center,axis,dims,deviation] = rectangles(masks);
    if mean(deviation)<best && max(deviation)<2*meanTolerance
        best = mean(deviation);
        plane = struct('images',{images},'masks',{masks},'tilt',tilt, ...
            'center',center,'axis',axis,'dims',dims);
    end
end
if best>=meanTolerance
    return
end
for k=1:n
    plane.images{k} = labkit.image.im2double(plane.images{k});
end
[distance,normal,depth] = edgeCosts(plane);
pairs = jigsaw_auto.assembly.boardPairs(distance,sides,zeros(4*n,1));
% Opposite edges contribute independent depth measurements. Pool the
% pitch as one additional observation for nearly equal square cuts.
pitch = median(depth);
if max(abs(depth-pitch))<=2
    depth = depth+(pitch-depth)/4;
end
piece = ceil((1:4*n)'/4);
center = plane.center(piece);
[i,j] = find(piece<piece.');
spin = -normal(i)./normal(j);
chosen = ismember([i j],sort(pairs,2),'rows');
delta = normal(i).*((depth(i)+depth(j))/2);
offset = center(i)+delta-spin.*center(j);
cost = distance(i+4*n*(j-1));
links = [piece(i) piece(j) cost real(spin) imag(spin) real(offset) imag(offset)];
primary = sortrows(links(chosen,:),3);
candidate = jigsaw_auto.assembly.fragmentLayout(plane.images,plane.masks,primary,zeros(0,2),zeros(0,2));
if all(candidate.groups==candidate.groups(1)) && size(candidate.pairs,1)>=n
    result = candidate;
    result.tilt = plane.tilt;
    result.candidates = [primary;sortrows(links(~chosen,:),3)];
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


function [distance,normal,depth] = edgeCosts(plane)
n = numel(plane.images);
normal = reshape((plane.axis.*[1 1i -1 -1i]).',[],1);
depth = reshape([plane.dims plane.dims].',[],1);
span = reshape([fliplr(plane.dims) fliplr(plane.dims)].',[],1);
% Skip two potentially contaminated raster layers. Sample cell centers
% at the typical edge resolution with a sample on the midpoint.
count = max(5,2*floor(median(span)/2)+1);
along = ((1:count)-.5)/count-.5;
outer = zeros(4*n,count,3);
inner = outer;
for k=1:n
    [h,w] = size(plane.masks{k});
    for j=4*k-3:4*k
        p = depth(j)/2-[2.5;3.5]+1i*span(j)*along;
        z = plane.center(k)+normal(j)*p;
        for channel=1:3
            band = interp2(plane.images{k}(:,:,channel),max(1,min(w,real(z))),max(1,min(h,imag(z))),'linear');
            outer(j,:,channel) = band(1,:);
            inner(j,:,channel) = band(2,:);
        end
    end
end
distance = jigsaw_auto.assembly.gradientCosts(outer,inner);
% One uncertain pixel per endpoint. When length distinguishes cuts,
% express relative mismatch in units of the typical fractional error.
% The absolute loss limits the effect of a clipped corner.
uncertainty = 2;
if median(abs(span-median(span)))>uncertainty
    distance = sqrt(distance)+median(span)*abs(log(span./span.'))/uncertainty;
end
piece = ceil((1:4*n)/4);
distance(piece==piece.') = inf;
end
