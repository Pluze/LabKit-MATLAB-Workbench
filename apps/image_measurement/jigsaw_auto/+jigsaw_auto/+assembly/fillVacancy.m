function plan = fillVacancy(cuts,camera,fit,missing)
% Remove the weak piece before measuring free space. A contact graph may
% otherwise explain a gap by placing two faces on the same material.
plan = [];
slope = fit.slope;
shear = fit.shear;
origin = (camera.center+shear*conj(camera.center))./(1+real(camera.center*conj(slope)));
shift = fit.position-fit.spin.*origin;
pitch = camera.pitch;
% Resolve a tenth of an edge with two cells. Only the initial position
% uses this raster. All registration residuals use the original rays.
step = pitch/20;
width = ceil(fit.width/step);
height = ceil(fit.height/step);
if width*height>2*numel(origin)*20^2
    return
end
grid = ((1:width)-.5+1i*((1:height).'- .5))*step;
occupied = real(grid)>fit.width | imag(grid)>fit.height;
for k=1:numel(origin)
    if k==missing
        continue
    end
    z = (grid-shift(k))/fit.spin(k);
    point = jigsaw_auto.assembly.projectPhoto(z,shear,slope)+camera.mid;
    x = real(point)-cuts.origins(k,2)+1;
    y = imag(point)-cuts.origins(k,3)+1;
    occupied = occupied | interp2(double(cuts.masks{k}),x,y,'linear',0)>.5;
end
% Exclude slivers less than a cell from occupied paper or the frame.
padded = jigsaw_auto.pixels.surround(occupied,[1 1],true);
distance = jigsaw_auto.pixels.distance(padded);
space = jigsaw_auto.pixels.components(distance(2:end-1,2:end-1)>1,4);
area = cellfun(@numel,space.PixelIdxList);
% After the one-cell inset a cavity must fit inside the projected
% paper area. A round piece can touch every side of a square hole
% while leaving its corners empty. Use the homography area Jacobian
% for each measured pixel, independent of the candidate rotation.
[y,x] = find(cuts.masks{missing});
ray = complex(x,y)+complex(cuts.origins(missing,2)-1,cuts.origins(missing,3)-1)-camera.mid;
projected = (1-abs(shear)^2)*sum((1+real(ray*conj(slope))).^(-3));
holes = find(area>.1*(pitch/step)^2 & area*step^2<=projected);
if isempty(holes)
    return
end
% Sample the neighborhood of each cavity centroid, allowing an
% asymmetric gap. Ten degrees is the capture range of the optical fit.
offset = (-1:1)+1i*(-1:1).';
rotations = exp(1i*(0:35)*pi/18);
angles = repmat(rotations,1,numel(offset));
motion = repelem(offset(:).',numel(rotations))*(pitch/10);
part = fit.owner==missing;
local = (fit.site(part)-fit.position(missing))/fit.spin(missing);
normals = fit.outward(part)/fit.spin(missing);
other = ~part;
% Map each grid cell to a measured contour, keeping its actual position
% and normal for scoring. Include the physical frame as four lines.
source = fit.site(other);
outward = fit.outward(other);
sites = zeros(height,width);
sites(cellIndex(source,step,height,width)) = (1:numel(source)).';
[~,nearest] = jigsaw_auto.pixels.distance(sites>0);
lookup = sites(nearest);
best = inf;
for j=1:numel(holes)
    center = mean(grid(space.PixelIdxList{holes(j)}))+motion;
    point = center+local.*angles;
    normal = normals.*angles;
    target = lookup(cellIndex(point,step,height,width));
    residual = point-source(target);
    opposite = -outward(target);
    score = abs(residual)+3*(1-real(normal.*conj(opposite)));
    directions = [-1 -1i 1 1i];
    limits = [0 0 fit.width fit.height];
    for edge=1:4
        unit = directions(edge);
        delta = real(point*conj(unit))-limits(edge);
        cost = abs(delta)+3*(1-real(normal*conj(unit)));
        frame = cost<score;
        residual(frame) = delta(frame)*unit;
        opposite(frame) = unit;
        score(frame) = cost(frame);
    end
    error = real(residual.*conj(opposite));
    agreement = max(0,real(normal.*conj(opposite)));
    loss = log(1+(error/1.5).^2)+.5*log(1+(abs(residual)/2.25).^2)+1-agreement;
    [value,index] = min(mean(loss,1));
    if value<best
        best = value;
        spin = fit.spin;
        spin(missing) = angles(index);
        shift(missing) = center(index)-spin(missing)*origin(missing);
        plan = struct('shift',shift,'spin',spin,'width',fit.width,'height',fit.height);
    end
end
end

function index = cellIndex(point,step,height,width)
column = min(width,max(1,round(real(point)/step)));
row = min(height,max(1,round(imag(point)/step)));
index = row+height*(column-1);
end
