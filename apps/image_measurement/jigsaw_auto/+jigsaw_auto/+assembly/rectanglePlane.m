function result = rectanglePlane(cuts)
% Fit the most constrained model first. Straight and curved cells,
% independent rectangular cuts and sheet edges share one sensor frame.
result = [];
n = numel(cuts.masks);
if n<4 || isempty(cuts.frame)
    return
end
hasGrid = any(mod(n,2:floor(sqrt(n)))==0);
origin = (fliplr(cuts.frame)+1)/2;
mid = complex(origin(1),origin(2));
span = max(cuts.frame);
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
[slope,shear] = jigsaw_auto.assembly.areaPlane(cellfun(@numel,points),center,span);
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
sampleCurves = hasGrid && ~resolved;
% Two substantial contacts on opposite rims are needed to constrain
% scale. Bound the subset search to distinguishable paths.
fitSheet = n>=5 && n<=24;
if sampleCurves || fitSheet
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
end
if sampleCurves
    result = jigsaw_auto.assembly.curvedFaces(cuts,points,rgb,desk,mid,span,shear,slope,contour);
end
if isempty(result) && hasGrid
    faces = variableFaces(cuts,points,rgb,desk,mid,span);
    if ~isempty(faces)
        result = jigsaw_auto.assembly.faceLayout(faces,zeros(0,2),zeros(0,2));
    end
end
if isempty(result) && fitSheet
    observation = struct('contour',{contour},'outward',{outward},'center',center, ...
        'span',span,'mid',mid,'slope',slope,'area',cellfun(@numel,points));
    observation.desk = desk;
    result = jigsaw_auto.assembly.sheetPlane(cuts,observation);
end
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

function faces = variableFaces(cuts,points,rgb,desk,mid,span)
% Estimate one camera with independent size, center and turn per rectangle.
faces = [];
n = numel(points);
[axial,oblique] = jigsaw_auto.assembly.estimateTilt(cuts.masks,cuts.origins,cuts.frame);
% Apparent area cannot constrain tilt if dimensions vary.
trials = unique([0 0;axial;oblique],'rows');
perimeter = cell(n,1);
for k=1:n
    mask = cuts.masks{k};
    edge = jigsaw_auto.pixels.perimeter(mask);
    perimeter{k} = edge(mask);
end
best = inf;
for k=1:size(trials,1)
    angle = complex(trials(k,1),trials(k,2));
    slope = angle/max(eps,abs(angle))*tan(abs(angle)*pi/180)/span;
    shear = (slope*span/(1+sqrt(1+(abs(slope)*span)^2)))^2;
    [center,axis,dims,deviation] = rectangles(points,perimeter,shear,slope);
    if mean(deviation)<best
        best = mean(deviation);
        pose = struct('center',center,'axis',axis,'dims',dims,'slope',slope,'shear',shear);
    end
end
% A three percent silhouette error is about one pixel on a 32 pixel face.
tolerance = .03;
if best>tolerance || min(pose.dims(:))<8
    return
end
fit = jigsaw_auto.assembly.fitFaces(rgb,mid,pose.center,pose.axis,pose.dims,pose.shear,pose.slope,true);
if min(fit.dims(:))<8 || abs(fit.shear)>.15 || abs(fit.slope)*span>tan(40*pi/180)
    return
end
% Allow up to one clipped corner on a face only when the ensemble
% still agrees to one pixel per 32 pixels of pitch.
[~,~,~,deviation] = rectangles(points,perimeter,fit.shear,fit.slope);
if max(deviation)>3*tolerance || mean(deviation)>tolerance
    return
end
faces = jigsaw_auto.assembly.sampleFaces(rgb,desk,fit);
end

function [center,axis,dims,residual] = rectangles(points,perimeter,shear,slope)
n = numel(points);
center = zeros(n,1);
axis = center;
dims = zeros(n,2);
residual = zeros(n,1);
for k=1:n
    sensor = points{k};
    scale = 1./(1+real(sensor*conj(slope)));
    weight = scale.^3/sum(scale.^3);
    plane = (sensor+shear*conj(sensor)).*scale;
    center(k) = sum(weight.*plane);
    z = plane-center(k);
    % Fourth cumulants add along the independent axes of a rectangle.
    % A filled w-by-h face gives -(w^4+h^4)/120 after alignment, even
    % at the aspect ratios where its fourth moment vanishes.
    fourth = sum(weight.*z.^4)-3*sum(weight.*z.^2)^2;
    if abs(fourth)<.1*sum(weight.*abs(z).^4)
        residual(k) = inf;
        continue
    end
    u = exp(1i*angle(-fourth)/4);
    axis(k) = u;
    p = z/u;
    dims(k,:) = sqrt(1+12*sum(weight.*[real(p) imag(p)].^2,1));
    boundary = p(perimeter{k});
    distance = [abs(real(boundary)) abs(imag(boundary))]+.5;
    residual(k) = mean(abs(max(distance./dims(k,:),[],2)-.5));
end
end
