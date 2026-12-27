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

function tilt = tiltAngle(slope,span)
tilt = atan(abs(slope)*span)*180/pi*[real(slope) imag(slope)]/max(eps,abs(slope));
end
