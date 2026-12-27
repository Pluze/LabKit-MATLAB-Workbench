function fit = alignRims(cuts,camera,observed,plan)
% Reopen a single unsupported pose only if the rest already explains
% the sheet. After moving it, refit every pose and the common camera.
[fit,missing,weak] = refine(camera,observed,plan,10);
if isempty(fit)
    return
end
original = fit;
if isempty(missing)
    % A misplaced turn can have the right neighbors and still leave a
    % quarter of one perimeter open. Refit it without discarding a valid
    % board unless the complete contour loss also improves.
    if camera.shared || isempty(weak)
        return
    end
    missing = weak;
else
    fit = [];
    if numel(missing)>1 || camera.shared
        return
    end
end
plan = jigsaw_auto.assembly.fillVacancy(cuts,camera,original,missing);
if isempty(plan)
    return
end
camera.shear = original.shear;
camera.slope = original.slope;
[trial,missing,weak] = refine(camera,observed,plan,14);
if isempty(trial) || ~isempty(missing)
    return
end
% Compare supported fits by their total loss. To rescue an unsupported
% piece, require strong refitted contours or enough measured area to
% cover the original cavity. A tangent circle can otherwise pass.
if isempty(fit)
    if isempty(weak) || plan.covers
        fit = trial;
    end
elseif trial.loss<fit.loss
    fit = trial;
end
end

function [fit,missing,weak] = refine(camera,observed,plan,iterations)
weak = [];
% Simultaneous point-to-line registration. Recompute contacts every pass,
% including those that cross a junction or reach a nonconsecutive piece.
fit = [];
missing = [];
span = camera.span;
pitch = camera.pitch;
slope = camera.slope;
shear = camera.shear;
base = camera.center;
spin = plan.spin;
position = plan.shift+spin.*((base+shear*conj(base))./(1+real(base*conj(slope))));
width = plan.width;
height = plan.height;
ray = observed.ray;
owner = observed.owner;
n = numel(base);
count = numel(ray);
% Two shifts per piece, four camera parameters, two sheet dimensions
% and either a shared direction or one rotation per fragment.
globalStart = 2*n;
angleStart = globalStart+6;
column = (1:n).';
if camera.shared
    column(:) = 1;
end
variables = angleStart+max(column);
rows = (1:count).';
axial = false(2,1);
for pass=0:iterations
    if min(width,height)<=0 || abs(shear)>.15 || abs(slope)*span>tan(40*pi/180)
        return
    end
    factor = 1./(1+real(ray*conj(slope)));
    origin = 1./(1+real(base*conj(slope)));
    center = (base+shear*conj(base)).*origin;
    q = (ray+shear*conj(ray)).*factor;
    turn = spin(owner);
    local = (q-center(owner)).*turn;
    point = local+position(owner);
    tangent = 1i*observed.normal;
    along = (tangent+shear*conj(tangent)-q.*real(tangent*conj(slope))).*turn;
    outward = -1i*along./max(eps,abs(along));
    [target,side,normal,error,gap,agreement] = contacts(point,outward,owner,width,height);
    if pass==iterations
        break
    end
    % Differentiate the change of each ray *relative* to its center.
    % A camera update must move both ends of an internal seam together.
    jacobian = zeros(count,variables);
    jacobian(rows+count*(2*owner-2)) = 1;
    jacobian(rows+count*(2*owner-1)) = 1i;
    warp = turn.*conj(ray.*factor-base(owner).*origin(owner))/pitch;
    change = turn.*q.*factor/(span*pitch);
    common = turn.*center(owner).*origin(owner)/(span*pitch);
    dx = common.*real(base(owner))-change.*real(ray);
    dy = common.*imag(base(owner))-change.*imag(ray);
    jacobian(:,globalStart+(1:4)) = [warp 1i*warp dx dy];
    jacobian(rows+count*(angleStart+column(owner)-1)) = 1i*local/pitch;
    inner = side==0;
    jacobian(inner,:) = jacobian(inner,:)-jacobian(target(inner),:);
    jacobian(side==3,globalStart+5) = -1;
    jacobian(side==4,globalStart+6) = -1i;
    design = real(jacobian.*conj(normal));
    % The initial correspondence window spans several sensor pixels.
    % Narrow it to the optical uncertainty as the contacts settle.
    radius = 1.2+min(3,4*(1-pass/iterations)^3);
    weight = observed.confidence.*agreement.^2./(1+(gap/radius).^2);
    weighted = (design.*weight).';
    gram = weighted*design;
    rhs = -weighted*error;
    % A pinhole camera weakly ties shear to perspective. A long sheet
    % otherwise trades shear against translation along every contact.
    b = slope*span;
    expected = (b/(1+sqrt(1+abs(b)^2)))^2;
    prior = [1 1i -b/2 -1i*b/2];
    cameraColumns = globalStart+(1:4);
    mass = count/n;
    gram(cameraColumns,cameraColumns) = gram(cameraColumns,cameraColumns)+mass*real(prior'*prior);
    rhs(cameraColumns) = rhs(cameraColumns)-mass*pitch*real(prior'*(shear-expected));
    % An axial camera needs only one perspective component. In the last
    % three fits suppress a secondary term if even across the sensor it
    % changes a typical side by less than one pixel. Refit the poses and
    % shear under that constraint rather than rounding the output angle.
    cross = [real(b);imag(b)];
    if pass==iterations-3 && max(abs(cross))*pitch>=1
        axial = abs(cross)*pitch<1;
    end
    fixed = globalStart+2+find(axial);
    active = true(variables,1);
    active(fixed) = false;
    step = zeros(variables,1);
    step(fixed) = -cross(axial)*pitch;
    regularized = gram+.12*eye(variables);
    step(active) = regularized(active,active)\(rhs(active)-regularized(active,fixed)*step(fixed));
    position = position+complex(step(1:2:globalStart),step(2:2:globalStart));
    shear = shear+complex(step(globalStart+1),step(globalStart+2))/pitch;
    update = cross+step(globalStart+(3:4))/pitch;
    update(axial) = 0;
    slope = complex(update(1),update(2))/span;
    width = width+step(globalStart+5);
    height = height+step(globalStart+6);
    spin = spin.*exp(1i*step(angleStart+column)/pitch);
end
% Three quarters of all boundary samples must meet a physical edge
% within the optical blur and point in the complementary direction.
near = abs(error)<1.5;
inlier = near & agreement>.6;
% Even a small piece must place a majority of its own outline within
% the optical band. Surplus contacts elsewhere cannot explain its gaps.
support = accumarray(owner,double(near),[n 1]);
minimumSupport = .75;
if mean(inlier)<minimumSupport
    return
end
loss = log(1+error.^2)+.5*log(1+(gap/1.5).^2)+1-agreement;
seam = side==0 & inlier;
fit = struct('position',position,'spin',spin,'shear',shear,'slope',slope, ...
    'width',width,'height',height,'loss',mean(loss),'contact', ...
    [owner(seam) owner(target(seam)) abs(error(seam)) loss(seam)]);
fit.owner = owner;
samples = accumarray(owner,1,[n 1]);
missing = find(2*support<=samples);
if ~isempty(missing)
    fit.site = point;
    fit.outward = outward;
    return
end
coverage = accumarray(owner,double(inlier),[n 1])./samples;
[low,index] = min(coverage);
if low<minimumSupport
    weak = index;
end
% Measure a single cut halfway between two intact faces. At the outer
% frame the straight edge alone defines the target. Bound the movement
% to two optical blur radii so a missing neighbor cannot redraw a face.
correction = error./(1+(side==0));
limit = 3;
fit.site = point-max(-limit,min(limit,correction)).*normal;
fit.outward = (normal+outward)/2;
end

function [target,side,normal,error,gap,agreement] = contacts(point,outward,owner,width,height)
% Neighbor bins bound the contact search by local contour density.
% A six-pixel band covers the initial optical search and a rounded corner.
count = numel(point);
x = real(point);
y = imag(point);
column = floor((x-min(x))/6);
row = floor((y-min(y))/6);
stride = max(row)+3;
bin = 2+row+stride*(column+1);
adjacent = bin+[-1 0 1 -1-stride -stride 1-stride -1+stride stride 1+stride];
[~,order] = sort(bin);
number = accumarray(bin,1,[max(adjacent(:)) 1]);
start = cumsum(number)-number;
repeats = number(adjacent(:));
range = repelem((1:numel(adjacent)).',repeats);
first = mod(range-1,count)+1;
offset = start(adjacent(:))-cumsum(repeats)+repeats;
second = order(offset(range)+(1:numel(range)).');
different = owner(first)~=owner(second);
first = first(different);
second = second(different);
cost = abs(point(first)-point(second))+3*(1+real(outward(first).*conj(outward(second))));
best = accumarray(first,cost,[count 1],@min);
winner = cost==best(first);
target = zeros(count,1);
target(first(winner)) = second(winner);
distance = [x y width-x height-y];
direction = [-1;-1i;1;1i];
[boundary,side] = min(abs(distance)+3*(1-real(outward*direction')),[],2);
outside = target==0 | boundary<best;
target(outside) = find(outside);
other = outward(target);
normal = outward-other;
normal = normal./max(eps,abs(normal));
normal(outside) = direction(side(outside));
error = real((point-point(target)).*conj(normal));
error(outside) = -distance(find(outside)+count*(side(outside)-1));
gap = abs(point-point(target));
gap(outside) = abs(error(outside));
other(outside) = -normal(outside);
agreement = max(0,-real(outward.*conj(other)));
side(~outside) = 0;
end
