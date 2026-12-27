function model = fitFaces(rgb,mid,center,axis,dims,shear,slope,uncertain)
% A single pitch denotes a square. The two axes of a rectangular cut
% have independent lengths but share a camera and one aspect ratio.
n = numel(center);
span = max(size(rgb,[1 2]));
quality = ones(n,1);
passes = 6+uncertain;
for pass=1:passes
    pitch = dims(1);
    if pass==3 && ~uncertain
        [center,axis] = rimDirections(rgb,mid,center,axis,pitch,shear,slope);
    end
    normal = reshape((axis.*[1 1i -1 -1i]).',[],1);
    [shape,along,extent,radius] = profile(dims,pass,uncertain);
    sizeAlong = repmat(shape([2 1 2 1]).',n,1);
    sizeAcross = repmat(shape([1 2 1 2]).',n,1);
    trace = sizeAlong.*along;
    point = center(ceil((1:4*n)'/4))+normal.*(sizeAcross/2+1i*trace);
    side = repmat(normal,numel(along),1);
    if uncertain
        stride = -1;
    else
        stride = 4*n;
    end
    [shift,weight] = jigsaw_auto.assembly.edgeTransition(rgb,mid,point(:),side,shear,slope,extent,radius,stride);
    observed = point(:)+side.*shift;
    sensor = jigsaw_auto.assembly.projectPhoto(observed,shear,slope);
    scale = 1./(1+real(sensor*conj(slope)));
    stretch = conj(side).*conj(sensor).*scale/pitch;
    grad = real(conj(side).*observed).*scale.*sensor/(pitch*span);
    % The first three unknowns (two translations and a rotation) are
    % local. Eliminate them before fitting the shared sides and camera.
    if isscalar(dims)
        sizeRate = repmat(.5,numel(side),1);
    else
        sizeRate = repmat(.5*eye(2),numel(side)/2,1);
    end
    design = [real(side) imag(side) -trace(:)/pitch sizeRate ...
        -real(stretch) imag(stretch) real(grad) imag(grad) shift].*weight;
    [pose,camera,quality] = step(design,quality,weight,shift,shear,slope,span,pitch,uncertain);
    center = center+complex(pose(:,1),pose(:,2));
    shear = shear+complex(camera(end-3),camera(end-2))/pitch;
    slope = slope+complex(camera(end-1),camera(end))/(pitch*span);
    dims = dims+camera(1:numel(dims)).';
    axis = axis.*exp(1i*pose(:,3)/dims(1));
end
model = struct('center',center,'axis',axis,'dims',dims,'shear',shear, ...
    'slope',slope,'quality',quality,'mid',mid);
end

function [shape,along,extent,radius] = profile(dims,pass,uncertain)
% Long narrow pieces have little room for an initial normal search.
shape = dims([1 end]);
if uncertain
    along = linspace(-.44,.44,17);
    radius = max(1.1,min(6,min(dims)/3)*.64^(pass-1));
    extent = ceil(2*radius)+1;
else
    along = linspace(-.4,.4,15);
    extents = [6 4 3.25 2.5 2.5 2.5];
    radii = [3 2 2.2 1.2 1.2 1.2];
    extent = extents(pass);
    radius = radii(pass);
end
end

function [pose,camera,strength] = step(design,trust,weight,shift,shear,slope,span,pitch,uncertain)
n = numel(trust);
d = size(design,2)-4;
rows = reshape(1:size(design,1),4,n,[]);
confidence = reshape(weight.^2./(1+shift.^2),4,n,[]);
strength = reshape(mean(mean(confidence,3),1),[],1);
local = zeros(3*n,d+1);
joint = zeros(d,d+1);
penalty = diag([.01 .01 .02]);
if uncertain
    penalty = 1e-6*eye(3);
    trust = trust/max(eps,sum(trust));
else
    trust(:) = 1;
end
for k=1:n
    part = design(reshape(rows(:,k,:),[],1),:);
    gram = part.'*part;
    delta = (gram(1:3,1:3)+penalty)\gram(1:3,4:end);
    local(3*k-2:3*k,:) = delta;
    joint = joint+trust(k)*(gram(4:end-1,4:end)-gram(4:end-1,1:3)*delta);
end
% Regularize in pixels of displacement on a typical face. In a population
% with unknown dimensions, initialize unresolved shear from the pinhole.
prior = zeros(d,1);
if uncertain
    projective = (slope*span/(1+sqrt(1+(abs(slope)*span)^2)))^2;
    residual = pitch*(projective-shear);
    prior(end-3:end-2) = [real(residual);imag(residual)];
    ridge = diag([.002*ones(1,d-4) .012 .012 .01 .01]);
else
    ridge = diag([.05 1 1 .3 .3]);
end
camera = (joint(:,1:d)+ridge)\(joint(:,d+1)+ridge*prior);
pose = reshape(local*[-camera;1],3,[]).';
end

function [centers,axes] = rimDirections(rgb,mid,center,axis,pitch,shear,slope)
% The fourth moment is unstable when the table hides one corner. Score
% a quarter-turn of possible directions before refining the common camera.
% Opposite sides must agree on one displacement and one physical width.
n = numel(center);
owner = ceil((1:4*n)'/4);
direction = reshape((axis.*[1 1i -1 -1i]).',[],1);
positions = -4:4;
along = linspace(-.4,.4,12);
stride = numel(owner);
offset = repmat([1;1;-1;-1],n,1);
peak = -ones(n,1);
centers = center;
axes = axis;
for k=-9:8
    spin = exp(1i*(k*pi/36));
    normal = direction*spin;
    line = center(owner)+normal.*(pitch/2+1i*pitch*along);
    side = repmat(normal,numel(along),1);
    distance = repmat(offset,numel(along),1).*positions;
    point = line(:)+side.*distance;
    outer = jigsaw_auto.assembly.samplePhoto(rgb,jigsaw_auto.assembly.projectPhoto(point+.6*side,shear,slope)+mid);
    inner = jigsaw_auto.assembly.samplePhoto(rgb,jigsaw_auto.assembly.projectPhoto(point-.6*side,shear,slope)+mid);
    change = sqrt(mean((outer-inner).^2,3));
    vote = jigsaw_auto.assembly.edgeFraction(change,outer,stride);
    strength = mean(reshape(vote,stride,numel(along),[]),2);
    strength = reshape(strength,4,n,[]);
    [value,where] = max(strength(1:2,:,:)+strength(3:4,:,:),[],3);
    score = sum(value,1).';
    use = score>peak;
    peak(use) = score(use);
    axes(use) = spin*axis(use);
    move = complex(positions(where(1,:)),positions(where(2,:))).';
    centers(use) = center(use)+axes(use).*move(use);
end
end
