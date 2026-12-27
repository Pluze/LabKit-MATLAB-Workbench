function geometry = sheetGeometry(sheet,pitch,tabbed)
% Measure the source pixels once, before choosing the output resolution.
% The camera metric and all local crops remain in sensor coordinates.
dims = size(sheet.mask);
parts = sheet.parts;
count = numel(parts);
anchors = zeros(count,2);
for k=1:count
    [row,col] = ind2sub(dims,parts{k});
    anchors(k,:) = [mean(col) mean(row)];
end
[scale,plane] = localScale(sheet,anchors,dims,pitch);
centers = zeros(count,3);
transforms = zeros(2,2,count);
origins = zeros(count,2);
crops = cell(count,1);
for k=1:count
    [row,col] = ind2sub(dims,parts{k});
    % A photographed cut needs enough margin for the optical edge and
    % the shadow. A scan uses the exact extent of the connected body.
    padding = 6*tabbed;
    origin = max(0,[min(col) min(row)]-1-padding);
    last = min(fliplr(dims),[max(col) max(row)]+padding);
    mask = false(last(2)-origin(2),last(1)-origin(1));
    mask(sub2ind(size(mask),row-origin(2),col-origin(1))) = true;
    crops{k} = mask;
    origins(k,:) = origin;
    [y,x] = find(boundary(mask));
    points = [x y]+origin;
    anchor = anchors(k,:);
    span = pitch*scale(k);
    if ~isempty(plane)
        % A normal lens approximates one frame width in focal pixels.
        % Remove local anisotropy before voting, preserving projected area.
        position = (anchor./fliplr(dims)-.5).*fliplr(dims)/max(dims);
        basis = (eye(2)+position.'*plane.')/(eye(2)+plane*plane.')^.5;
        basis = basis/sqrt(det(basis));
        points = (points-anchor)/basis.';
    end
    [center,angle] = shoulders(points,span);
    if sheet.table && isempty(plane) && norm(center-[median(col) median(row)])>.23*pitch
        % Detached fibres can attract the shoulder vote away from the
        % center of the largest inscribed disk.
        depth = jigsaw_auto.pixels.distance(~jigsaw_auto.pixels.surround(mask,[1 1]));
        depth = depth(2:end-1,2:end-1);
        [y,x] = find(depth>.75*max(depth(:)));
        center = [median(x) median(y)]+origin;
    end
    if abs(angle)<.015 && ~sheet.varying
        % An axis-aligned scan should land exactly on pixel centers.
        angle = 0;
        center = round(center-.5)+.5;
    end
    transform = [cos(angle) -sin(angle);sin(angle) cos(angle)];
    if sheet.varying
        [center,transform] = adjustShoulders(points,center,transform,span);
    end
    if ~isempty(plane)
        center = anchor+center*basis.';
        transform = basis*transform;
    end
    if tabbed
        % The optical search starts at the centroid, independent of
        % displaced silhouette shoulders. Keep their local axes.
        center = anchor;
    end
    transforms(:,:,k) = transform;
    centers(k,:) = [center atan2(transform(2,1),transform(1,1))];
end
geometry = struct('scale',scale,'projected',~isempty(plane),'centers',centers, ...
    'transforms',transforms,'origins',origins,'crops',{crops});
end

function [scale,plane] = localScale(sheet,anchors,dims,pitch)
count = size(anchors,1);
scale = ones(count,1);
plane = [];
if ~sheet.varying
    return
end
areas = cellfun(@numel,sheet.parts);
if sheet.estimated
    coordinates = (anchors-fliplr(dims)/2)/max(dims);
    [~,plane] = jigsaw_auto.geometry.areaPlane(coordinates,areas);
end
position = anchors./fliplr(dims)-.5;
if ~isempty(plane)
    depth = 1+position.*fliplr(dims)/max(dims)*plane;
    scale = depth.^1.5;
    scale = scale/sqrt(mean(scale.^2));
    return
end
% Allow slowly varying apparent pitch. Reject estimates displaced by
% a typical tab before the next fit, and limit extrapolation at corners.
design = [ones(count,1) position sum(position.^2,2)];
target = sqrt(areas(:))/pitch;
keep = true(count,1);
for pass=1:3
    scale = design*(design(keep,:)\target(keep));
    keep = abs(scale-target)<.15;
end
scale = max(.75,min(1.25,scale));
end

function rim = boundary(mask)
% Four-connected foreground boundary with open crop margins.
rim = mask;
rim(2:end-1,2:end-1) = mask(2:end-1,2:end-1) & ...
    ~(mask(1:end-2,2:end-1) & mask(3:end,2:end-1) & ...
    mask(2:end-1,1:end-2) & mask(2:end-1,3:end));
end

function [center,angle] = shoulders(points,pitch)
% Four complete corners give exact coordinates on an axis-aligned scan.
x = points(:,1);
y = points(:,2);
[~,index] = max([x+y x-y -x+y -x-y],[],1);
corners = points(index,:);
if isequal(corners-min(corners),(pitch-1)*[1 1;1 0;0 1;0 0])
    center = mean(corners);
    angle = 0;
    return
end
origin = mean(points);
x = x-origin(1);
y = y-origin(2);
% Both axes use the same two-degree bins over a quarter turn. Refine
% the best orientation within one bin to a quarter degree.
angles = (-44:2:46)*pi/180;
for pass=1:2
    c = cos(angles);
    s = sin(angles);
    [score,offset] = vote([x*c+y*s y*c-x*s],pitch);
    count = numel(angles);
    [~,k] = max(score(1:count)+score(count+1:end)-.001*abs(angles));
    angle = angles(k);
    center = [origin(1)+offset(k)*c(k)-offset(count+k)*s(k) ...
        origin(2)+offset(k)*s(k)+offset(count+k)*c(k)];
    angles = angle+(-2:.25:2)*pi/180;
end
end

function [score,offset] = vote(projection,pitch)
% Fold opposite shoulders onto a common zero, then refine each
% histogram peak with samples within a little over one pixel.
distance = projection-sign(projection)*(pitch-1)/2;
radius = ceil(pitch);
height = 2*radius+1;
bins = min(height,max(1,round(distance)+radius+1));
index = bins+(0:size(distance,2)-1)*height;
counts = accumarray(index(:),1,[height*size(distance,2) 1]);
[~,peak] = max(reshape(counts,height,[]));
offset = peak-radius-1;
for pass=1:2
    near = abs(distance-offset)<1.1;
    offset = sum(distance.*near)./max(1,sum(near));
end
score = sum(max(0,1-abs(distance-offset).^2));
end

function [center,transform] = adjustShoulders(points,center,transform,span)
local = (points-center)*transform;
x = shoulderFit(local(:,1),local(:,2),span);
y = shoulderFit(local(:,2),local(:,1),span);
transform = transform/[1 -x(3);-y(3) 1];
center = center+(transform*[x(1);y(1)]).';
transform = transform*diag(1+2*[x(2) y(2)]/span);
end

function coefficients = shoulderFit(normal,along,pitch)
% Fit translation, width and shear on the two straight flanks. A
% quarter pitch at the center is reserved for the tab or socket.
residual = normal-sign(normal)*(pitch-1)/2;
use = abs(residual)<max(2,.055*pitch) & abs(along)>.25*pitch & abs(along)<.46*pitch;
coefficients = zeros(3,1);
if nnz(use)<8 || min(nnz(use & normal>0),nnz(use & normal<0))<3
    return
end
design = [ones(nnz(use),1) sign(normal(use)) along(use)];
residual = residual(use);
for pass=1:3
    weight = 1./(1+(residual-design*coefficients).^2);
    coefficients = (design.'*(weight.*design)+diag([1 2 pitch]))\(design.'*(weight.*residual));
end
% Larger shear would rotate an entire shoulder beyond the fitted band.
if abs(coefficients(3))>.12
    coefficients(:) = 0;
end
end
