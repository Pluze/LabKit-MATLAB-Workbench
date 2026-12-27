function [result,tilt,observation] = photoPlane(cuts,hasGrid)
% Estimate one camera without knowing the aspect ratio, then check
% whether the contours support a lattice or two opposite paper edges.
result = [];
observation = [];
origin = (fliplr(cuts.frame)+1)/2;
mid = complex(origin(1),origin(2));
span = max(cuts.frame);
n = numel(cuts.masks);
desk = true(cuts.frame);
points = cell(n,1);
center = zeros(n,1);
for k=1:n
    [y,x] = find(cuts.masks{k});
    x = x+cuts.origins(k,2)-1;
    y = y+cuts.origins(k,3)-1;
    desk(sub2ind(cuts.frame,y,x)) = false;
    points{k} = complex(x,y)-mid;
    center(k) = mean(points{k});
end
[slope,shear,initial] = jigsaw_auto.assembly.areaPlane(cellfun(@numel,points),center,span);
% Preserve the untrimmed area estimate for unequal rectangles.
tilt = tiltAngle(initial,span);
rgb = labkit.image.im2double(cuts.photo);
resolved = jigsaw_auto.sourceFiles.resolvedContours(cuts.masks);
if hasGrid
    faces = straightFaces(points,rgb,desk,mid,span,shear,slope,resolved);
    if ~isempty(faces)
        result = jigsaw_auto.assembly.faceLayout(faces,zeros(0,2),zeros(0,2));
        return
    end
end
% The curved profile samples 25 normals over four fifths of a side.
% Once their spacing exceeds the blur band, a narrow notch can fall
% between samples. The sheet model uses the full contour at any pitch.
sampleFaces = hasGrid && ~resolved;
% Two substantial contacts on opposite rims are needed to constrain
% scale. Bound the subset search to distinguishable paths.
fitSheet = n>=5 && n<=24;
if ~sampleFaces && ~fitSheet
    return
end
contour = cell(n,1);
outward = cell(n,1);
for k=1:n
    padded = double(jigsaw_auto.pixels.surround(cuts.masks{k},[1 1]));
    [y,x,vertical] = find(diff(padded,1,1));
    [v,u,horizontal] = find(diff(padded,1,2));
    curve = [complex(x-1,y-.5);complex(u-.5,v-1)];
    contour{k} = curve(:)+complex(cuts.origins(k,2)-1,cuts.origins(k,3)-1)-mid;
    outward{k} = [-1i*vertical;-horizontal];
end
if sampleFaces
    result = curvedFaces(cuts,points,rgb,desk,mid,span,shear,slope,contour);
end
if isempty(result) && fitSheet
    observation = struct('contour',{contour},'outward',{outward},'center',center, ...
        'span',span,'mid',mid,'slope',slope,'area',cellfun(@numel,points));
    observation.desk = desk;
end
end

function tilt = tiltAngle(slope,span)
tilt = atan(abs(slope)*span)*180/pi*[real(slope) imag(slope)]/max(eps,abs(slope));
end

function faces = straightFaces(points,rgb,desk,mid,span,shear,slope,resolved)
% A projective plane has four degrees of freedom after removing one
% common similarity. Separate shear and perspective so a wrong focal
% length need not turn a square into a rectangle.
faces = [];
n = numel(points);
center = zeros(n,1);
dims = zeros(n,2);
axis = zeros(n,1);
for k=1:n
    z = points{k};
    scale = 1./(1+real(z*conj(slope)));
    weights = scale.^3/sum(scale.^3);
    rectified = (z+shear*conj(z)).*scale;
    center(k) = sum(weights.*rectified);
    local = rectified-center(k);
    fourth = sum(weights.*local.^4);
    % A square retains 3/7 of the radial fourth moment. A round
    % silhouette has no reliable direction even on a high-contrast desk.
    if abs(fourth)<.1*sum(weights.*abs(local).^4)
        return
    end
    axis(k) = exp(.25i*angle(-fourth));
    p = local/axis(k);
    dims(k,:) = sqrt(1+12*sum(weights.*[real(p) imag(p)].^2,1));
end
pitch = median(dims(:));
if pitch<8 || median(abs(dims(:)-pitch))>.1*pitch
    return
end
fit = jigsaw_auto.assembly.fitFaces(rgb,mid,center,axis,pitch,shear,slope,false);
center = fit.center;
axis = fit.axis;
pitch = fit.dims;
shear = fit.shear;
slope = fit.slope;
normal = reshape((axis.*[1 1i -1 -1i]).',[],1);
heading = slope/max(eps,abs(slope));
width = round(pitch/abs(1-shear*conj(heading)^2));
if width<8 || abs(shear)>.15 || abs(slope)*span>tan(40*pi/180)
    return
end
% Verify the upgraded outline against both independent observations.
% An abrupt contour may fit mean dimension even on curved pieces.
for k=1:n
    z = points{k};
    scale = 1./(1+real(z*conj(slope)));
    q = ((z+shear*conj(z)).*scale-center(k))/axis(k);
    weights = (1-abs(shear)^2)*scale.^3/pitch^2;
    inside = max(0,min(1,.5+pitch/2-max(abs(real(q)),abs(imag(q)))));
    hit = sum(weights.*inside);
    % A tab can leave most of a straight shoulder intact. Reject a
    % square if more than one row of material lies beyond two blur
    % bands. Tolerate small sensor islands and single-pixel raggedness.
    outside = max(abs(real(q)),abs(imag(q)))>pitch/2+4;
    if (resolved && sum(weights(outside))*pitch>1) || hit < .6*(1+sum(weights)-hit)
        return
    end
end
positions = center(ceil((1:4*n)'/4));
point = positions+normal.*(pitch/2+1i*pitch*linspace(-.4,.4,21));
side = repmat(normal,21,1);
signal = jigsaw_auto.assembly.samplePhoto(rgb,jigsaw_auto.assembly.projectPhoto(point(:)+side.*(-3.5:.5:3.5),shear,slope)+mid);
gradient = sqrt(mean((signal(:,3:end,:)-signal(:,1:end-2,:)).^2,3));
peak = max(gradient,[],2);
weight = peak./(peak+.075);
% A few high-contrast shoulders can conceal a notch. Require at least
% three quarters of the edge samples to fall inside the half-maximum
% of the observed transition, including dimly lit sides.
supported = gradient(:,7)>.5*peak;
if mean(supported)<.75 || sum(weight.*gradient(:,7))<.8*sum(weight.*peak)
    return
end
faces = jigsaw_auto.assembly.sampleFaces(rgb,desk,fit);
end

function result = curvedFaces(cuts,points,rgb,desk,mid,span,shear,slope,contour)
% Each side may bulge past its nominal cell. Recover the shared pitch
% only if the camera-corrected areas and outer edge votes support it.
result = [];
n = numel(points);
area = zeros(n,1);
for k=1:n
    z = points{k};
    area(k) = sum((1-abs(shear)^2)./(1+real(z*conj(slope))).^3);
end
pitch = sqrt(mean(area));
if pitch<8 || std(sqrt(area))>.07*pitch
    return
end
curves = cell(1,n);
axis = zeros(n,1);
quality = zeros(n,1);
direction = exp(1i*pi/90*(0:179));
for k=1:n
    source = contour{k};
    q = (source+shear*conj(source))./(1+real(source*conj(slope)));
    curves{k} = q;
    support = jigsaw_auto.assembly.rimVotes(q,direction);
    [~,j] = max(sum(reshape(support.^2,[],4),2));
    axis(k) = direction(j);
    quality(k) = max(support);
end
consensus = mean(axis.^4);
if abs(consensus)>.65
    axis(:) = exp(.25i*angle(consensus));
end
if median(quality)<.6*pitch
    return
end
center = zeros(n,1);
for k=1:n
    z = curves{k}/axis(k);
    local = z-mean(z);
    count = max(1,round(.01*numel(local)));
    bounds = sort([real(local) imag(local)],1);
    midline = (bounds(count,:)+bounds(end+1-count,:))/2;
    center(k) = axis(k)*(mean(z)+complex(midline(1),midline(2))*.5);
end
grid = struct('pitch',pitch,'center',center,'axis',axis,'span',span, ...
    'slope',slope,'shear',shear,'shared',abs(consensus)>.65);
[shape,boundary,normal,along] = crossSections(curves,grid);
% Subtract the intercept and slope of every profile before comparing
% complementary deviations. Otherwise orientation noise looks like a cut.
residual = shape-mean(shape,2);
residual = residual-(residual*along.')*along/sum(along.^2);
straight = sqrt(mean(residual.^2,2));
if mean(straight)<.025*pitch
    return
end
bend = zeros(4*n);
for k=1:4*n
    bend(:,k) = sqrt(mean((residual+fliplr(residual(k,:))).^2,2));
end
piece = ceil((1:4*n)'/4);
corrected = jigsaw_auto.assembly.deskLight(rgb,desk);
x = jigsaw_auto.assembly.samplePhoto(corrected,jigsaw_auto.assembly.projectPhoto(boundary-2*normal,shear,slope)+mid);
y = jigsaw_auto.assembly.samplePhoto(corrected,jigsaw_auto.assembly.projectPhoto(boundary-3*normal,shear,slope)+mid);
distance = jigsaw_auto.assembly.gradientCosts(x,y,true);
distance = distance/max(eps,median(distance(:)));
distance(piece==piece.') = inf;
% A join replaces two outer edges. Use twice the one-pixel boundary
% uncertainty as one log unit of appearance evidence.
shapeCost = (bend-(straight+straight.'))/2;
faces = struct('faceAxis',axis,'shapeCost',shapeCost,'matrix',distance);
empty = zeros(0,2);
[pairs,board] = jigsaw_auto.assembly.faceBoard(faces,empty,empty);
% Once the topology is fixed, recalculate the observations. A few degrees
% of angular error can point the first scan at the wrong end of a cut.
for pass=1:2
    if pass>1
        [shape,boundary,normal] = crossSections(curves,grid);
    end
    side = repmat(normal,size(shape,2),1);
    [delta,confidence] = jigsaw_auto.assembly.edgeTransition(rgb,mid,boundary(:),side,grid.shear,grid.slope,3.5,1.8,0);
    height = shape+reshape(delta,size(shape));
    ray = jigsaw_auto.assembly.projectPhoto(boundary+normal.*reshape(delta,size(shape)),grid.shear,grid.slope);
    weight = reshape(confidence,size(shape));
    [local,camera,deviation,profile] = jigsaw_auto.assembly.alignFaces(pairs,grid,height,weight,ray);
    grid = moveGrid(grid,local,camera);
    if grid.pitch<8 || abs(grid.shear)>.15 || abs(grid.slope)*span>tan(40*pi/180)
        return
    end
    if pass==1
        for k=1:n
            raw = jigsaw_auto.assembly.projectPhoto(curves{k},shear,slope);
            curves{k} = (raw+grid.shear*conj(raw))./(1+real(raw*conj(grid.slope)));
        end
    end
end
% The profile search resolves about two camera pixels. Never inflate that
% uncertainty to accommodate concentrated errors on a large face.
if deviation>min(2,.05*pitch)
    return
end
unit = grid.slope/max(eps,abs(grid.slope));
shrinkage = (2*grid.shear+shear)/3;
width = round(grid.pitch/abs(1-shrinkage*conj(unit)^2));
% Sample image and mask together on the accepted physical plane.
extent = width;
samples = -extent:extent;
z = samples+1i*samples.';
tiles = cell(1,n);
masks = cell(1,n);
for k=1:n
    source = jigsaw_auto.assembly.projectPhoto(grid.center(k)+z*grid.pitch/width,grid.shear,grid.slope)+mid;
    tiles{k} = jigsaw_auto.assembly.samplePhoto(rgb,source);
    x = real(source)-cuts.origins(k,2)+1;
    y = imag(source)-cuts.origins(k,3)+1;
    masks{k} = interp2(double(cuts.masks{k}),x,y,'linear',0)>.5;
end
faces.tiles = tiles;
faces.masks = masks;
faces.faceAxis = grid.axis;
faces.width = width;
faces.tilt = tiltAngle(grid.slope,span);
faces.profile = profile;
result = jigsaw_auto.assembly.faceLayout(faces,empty,empty,pairs,board);
end

function [shape,boundary,normal,along] = crossSections(curves,grid)
n = numel(curves);
normal = reshape((grid.axis.*[1 1i -1 -1i]).',[],1);
along = grid.pitch*linspace(-.4,.4,25);
shape = zeros(4*n,numel(along));
for k=1:n
    for j=4*k-3:4*k
        q = (curves{k}-grid.center(k))/normal(j);
        [~,ids] = min(abs(imag(q)-along)-.14*real(q),[],1);
        shape(j,:) = real(q(ids));
    end
end
shape = conv2([shape(:,1) shape shape(:,end)],[.21 .58 .21],'valid');
piece = ceil((1:4*n)'/4);
boundary = grid.center(piece)+normal.*(shape+1i*along);
end

function grid = moveGrid(grid,local,camera)
origin = jigsaw_auto.assembly.projectPhoto(grid.center,grid.shear,grid.slope);
grid.shear = grid.shear+complex(camera(2),camera(3))/grid.pitch;
grid.slope = grid.slope+complex(camera(4),camera(5))/(grid.pitch*grid.span);
grid.center = (origin+grid.shear*conj(origin))./(1+real(origin*conj(grid.slope)));
grid.center = grid.center-.5*grid.axis.*complex(local(:,1),local(:,2));
grid.axis = grid.axis.*exp(2i*local(:,3)/grid.pitch);
grid.pitch = grid.pitch+camera(1);
end
