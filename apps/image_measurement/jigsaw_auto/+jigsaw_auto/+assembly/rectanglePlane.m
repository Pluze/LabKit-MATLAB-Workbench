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
[distance,normal,depth] = edgeCosts(plane);
pairs = boardPairs(distance,sides);
% Opposing boundaries each have about one pixel of uncertainty. If
% every side agrees within that band, pool the pitch to avoid adding
% an independent rounding error at each step across a uniform grid.
pitch = median(plane.dims(:));
if max(abs(plane.dims(:)-pitch))<=2
    % Shrink the two-pixel band by at most half a pixel per face.
    % Full replacement can force neighboring masks to overlap.
    depth = depth+(pitch-depth)/4;
end
% Keep other relative poses for manual repair, after the chosen seams.
piece = ceil((1:4*n)'/4);
center = plane.center(piece);
[i,j] = find(piece<piece.');
spin = -normal(i)./normal(j);
offset = center(i)+normal(i).*(depth(i)+depth(j))/2-spin.*center(j);
cost = distance(i+4*n*(j-1));
links = [piece(i) piece(j) cost real(spin) imag(spin) real(offset) imag(offset)];
chosen = ismember([i j],sort(pairs,2),'rows');
primary = sortrows(links(chosen,:),3);
for k=1:n
    plane.images{k} = labkit.image.im2double(plane.images{k});
end
candidate = jigsaw_auto.assembly.fragmentLayout(plane.images,plane.masks,primary,zeros(0,2),zeros(0,2));
% Reject layouts that lost their closing contact during the overlap test.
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
    u = exp(1i*angle(-mean(z.^4))/4);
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
a = reshape(profiles,4*n,[]);
b = reshape(flip(profiles,2),4*n,[]);
% Relative length disagreement and RMS color mismatch are dimensionless.
distance = sqrt(max(0,sum(a.^2,2)+sum(b.^2,2)'-2*a*b')/size(a,2))+abs(log(span./span'));
piece = ceil((1:4*n)/4);
distance(piece==piece.') = inf;
end

function pairs = boardPairs(distance,sides)
% Compare every factorization by mean seam error so an elongated board
% does not win simply by having fewer internal edges.
best = inf;
pairs = zeros(0,2);
edge = @(x,d) x-mod(x-1,4)+mod(x-1+d,4);
for side=sides
    grid = [side size(distance,1)/(4*side)];
    % Retain competing orientations until both neighbors can vote.
    beamWidth = 300;
    layout = jigsaw_auto.assembly.searchFrame(distance,zeros(size(distance,1),1),grid,beamWidth);
    top = layout(1:end-1,:);
    bottom = layout(2:end,:);
    left = layout(:,1:end-1);
    right = layout(:,2:end);
    a = [edge(top(:),2);edge(left(:),1)];
    b = [bottom(:);edge(right(:),3)];
    score = mean(distance(a+size(distance,1)*(b-1)));
    if score<best
        best = score;
        pairs = [a b];
    end
end
end
