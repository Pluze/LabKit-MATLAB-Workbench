function result = sheetPlane(cuts,camera)
% Compete a complete interior partition with two paths along opposite
% rims. Evaluate both in the same sensor measurements after registration.
result = [];
n = numel(camera.contour);
camera.pitch = sqrt(mean(camera.area));
if camera.pitch<12 || min(camera.area)<.12*mean(camera.area)
    return
end
rgb = labkit.image.im2double(cuts.photo);
corrected = jigsaw_auto.assembly.deskLight(rgb,camera.desk);
observed = locateRim(camera,rgb);
winner = [];
if n<=24
    aligned = paperDirections(camera);
    if abs(aligned.slope)*aligned.span<=tan(40*pi/180)
        frame = describeRim(aligned,observed,corrected);
        proposals = jigsaw_auto.assembly.rimPaths(frame);
        best = inf;
        for k=1:numel(proposals)
            plan = proposals{k};
            fit = jigsaw_auto.assembly.alignRims(cuts,aligned,observed,plan);
            if isempty(fit)
                continue
            end
            % One independent observation per quarter of a typical boundary.
            score = plan.cost+4*n*fit.loss;
            if score<best
                winner = fit;
                best = score;
            end
        end
    end
end
% A partition with independent turns and unequal areas cannot use an
% area-derived vanishing point. Initialize in the sensor plane.
camera.shared = false;
camera.slope = 0;
camera.shear = 0;
plan = jigsaw_auto.assembly.partitionPlan(camera,observed,corrected);
if ~isempty(plan)
    fit = jigsaw_auto.assembly.alignRims(cuts,camera,observed,plan);
    if ~isempty(fit) && (isempty(winner) || fit.loss<winner.loss)
        winner = fit;
    end
end
if ~isempty(winner)
    result = jigsaw_auto.assembly.sheetLayout(cuts,camera,rgb,winner);
end
end

function camera = paperDirections(camera)
% Parallel paper edges in a common orientation converge in a photograph.
% Estimate their two vanishing directions without equating fragment areas.
n = numel(camera.contour);
directions = exp(1i*(0:359)*pi/180);
support = zeros(n,numel(directions));
axes = zeros(n,1);
for k=1:n
    votes = jigsaw_auto.assembly.rimVotes(camera.contour{k},directions);
    support(k,:) = votes;
    [~,index] = max(sum(reshape(votes.^2,[],4),2));
    axes(k) = directions(index);
end
camera.shared = abs(mean(axes.^4))>.5;
prior = camera.slope*camera.span;
if camera.shared
    [~,index] = max(sum(reshape(sum(support.^3,1),[],4),2));
    normals = directions(index)*[1 1i -1 -1i];
    center = camera.center/camera.span;
    slope = 0;
    % Narrow the angular window from about six to two degrees. Each
    % direction contributes at most two lines, even on a long edge.
    for radius=[.1 .06 .045 .04 .035]
        shear = (slope/(1+sqrt(1+abs(slope)^2)))^2;
        point = (center+shear*conj(center))./(1+real(center*conj(slope)));
        depth = real(point.*conj(normals));
        form = normals+shear*conj(normals)-depth*slope;
        delta = angle(directions./form(:));
        weight = repmat((support/camera.pitch).^6,4,1).*exp(-.5*(delta/radius).^2);
        mass = sum(weight,2);
        motion = sum(weight.*delta,2)./max(eps,mass);
        derivative = depth.*normals;
        design = [imag(derivative(:)) -real(derivative(:)) ones(numel(depth),1)];
        rows = (design.*min(2,mass)).';
        % Keep a weak area prior in poorly constrained directions.
        error = prior-slope;
        step = (rows*design+diag([.06 .06 1]))\(rows*motion+.06*[real(error);imag(error);0]);
        slope = slope+complex(step(1),step(2));
        normals = normals*exp(1i*step(3));
    end
    camera.directions = repmat(normals.',n,1);
else
    % Independent turns remove the vanishing point constraint. Unequal
    % area is a second source of slope variation, so shrink this prior.
    slope = 2*prior/3;
end
camera.shear = (slope/(1+sqrt(1+abs(slope)^2)))^2;
camera.slope = slope/camera.span;
camera.pitch = sqrt(mean(camera.area.*(1-abs(camera.shear)^2) ...
    ./(1+real(camera.center*conj(camera.slope))).^3));
end

function observed = locateRim(camera,rgb)
% Measure the transition along an outward normal averaged over the blur
% radius. Preserve the sensor ray for every future change of camera.
count = cellfun(@numel,camera.contour);
n = numel(count);
points = vertcat(camera.contour{:});
normal = zeros(size(points));
start = 0;
for k=1:n
    z = camera.contour{k};
    rows = start+(1:count(k));
    for first=1:256:count(k)
        block = first:min(first+255,count(k));
        weight = exp(-.5*(abs(z(block)-z.')/2.5).^2);
        v = weight*camera.outward{k};
        normal(rows(block)) = v./max(eps,abs(v));
    end
    start = start+count(k);
end
steps = -3.5:.5:3.5;
signal = jigsaw_auto.assembly.samplePhoto(rgb,points+camera.mid+normal.*steps);
gradient = sqrt(mean((signal(:,3:end,:)-signal(:,1:end-2,:)).^2,3));
offset = steps(2:end-1);
weight = gradient.^3.*exp(-.5*(offset/1.1).^2);
shift = (weight*offset.')./max(eps,sum(weight,2));
peak = max(gradient,[],2);
observed.ray = points+normal.*shift;
observed.normal = normal;
observed.confidence = peak./(.1+peak);
observed.owner = repelem((1:n).',count);
end

function frame = describeRim(camera,observed,rgb)
% Express one fragment in a local frame with its proposed exterior on
% top. The left and right contours may end at different T junctions.
pitch = camera.pitch;
n = numel(camera.contour);
m = 4*n;
depth = linspace(1,1.8*pitch-1,min(96,floor(1.8*pitch)-1));
across = linspace(-1.3,1.3,51)*pitch;
left = zeros(m,numel(depth));
right = left;
present = false(size(left));
height = zeros(m,numel(across));
evidence = zeros(m,3);
bounds = zeros(m,2);
origin = zeros(m,1);
axis = zeros(m,1);
directions = exp(1i*(0:359)*pi/180);
for k=1:n
    z = observed.ray(observed.owner==k);
    points = (z+camera.shear*conj(z))./(1+real(z*conj(camera.slope)));
    choices = (4*k-3:4*k).';
    if camera.shared
        axis(choices) = camera.directions(choices);
    else
        % Retain distinct peaks, not four variants of one straight edge.
        votes = jigsaw_auto.assembly.rimVotes(points,directions);
        for j=4*k-3:4*k
            [~,best] = max(votes);
            axis(j) = 1i*directions(best);
            votes(real(directions/directions(best))>cos(24*pi/180)) = 0;
        end
    end
    for j=4*k-3:4*k
        local = points/axis(j);
        [edge,top] = support(imag(local));
        offset = complex(mean(real(local)),edge);
        origin(j) = offset*axis(j);
        local = local-offset;
        [lo,start] = support(real(local));
        [hi,finish] = support(-real(local));
        bounds(j,:) = [lo -hi];
        evidence(j,:) = [start top finish]/(pitch*(abs(real(axis(j)))+abs(imag(axis(j)))));
        x = real(local);
        y = imag(local);
        left(j,:) = envelope(-x,y,depth)*(-1);
        right(j,:) = envelope(x,y,depth);
        present(j,:) = depth<max(y)-.5 & right(j,:)>left(j,:)+3;
        height(j,:) = envelope(y,x,across).*(across>lo & across<-hi);
    end
end
frame = struct('pitch',pitch,'axis',axis,'origin',origin,'bounds',bounds, ...
    'outer',-min(1.4,evidence),'height',height,'across',across);
% Measure a short band of print inside the optical transition.
interior = 1.7:3.7;
inside = zeros(m,numel(depth),9);
outside = inside;
for k=1:numel(interior)
    slots = 3*k-2:3*k;
    inside(:,:,slots) = observe(left+interior(k)+1i*depth);
    outside(:,:,slots) = observe(right-interior(k)+1i*depth);
end
frame.color = observe(across+1i*(height-2.5));
[frame.cost,frame.shift] = sideCost(pitch,depth,left,right,present,inside,outside);

    function value = observe(q)
        source = jigsaw_auto.assembly.projectPhoto(origin+axis.*q,camera.shear,camera.slope);
        value = jigsaw_auto.assembly.samplePhoto(rgb,source+camera.mid);
    end
end

function [edge,strength] = support(x)
% Trim three extreme crossings before estimating a line with pixel noise.
head = mink(x,4);
edge = head(4)-.25;
for pass=1:3
    weight = exp(-.5*((x-edge)/.85).^2);
    strength = sum(weight);
    edge = sum(x.*weight)/max(eps,strength);
end
end

function height = envelope(x,y,levels)
% Allow one pixel of lateral scatter for about eight pixels of depth.
[~,index] = min(abs(y-levels)-.13*x,[],1);
height = reshape(x(index),1,[]);
end

function [cost,shift] = sideCost(pitch,depth,left,right,present,inside,outside)
% Estimate translation on the first part of a cut, then extend only
% while it agrees. A new neighbor can start halfway along a contour.
m = size(left,1);
cost = inf(m);
shift = zeros(m);
for j=1:m
    valid = present & present(j,:);
    gap = right-left(j,:);
    first = gap;
    first(~valid | depth>.68*pitch) = NaN;
    spacing = median(first,2,'omitnan');
    spacing(~isfinite(spacing)) = 0;
    for pass=1:3
        weight = valid./(1+((gap-spacing)/1.5).^2);
        spacing = sum(gap.*weight,2)./max(.01,sum(weight,2));
    end
    shift(:,j) = spacing;
    difference = outside-inside(j,:,:);
    % Partial exposure correction preserves the evidence of a color step.
    difference = difference-.4*mean(mean(difference,3),2);
    color = log(1+mean(difference.^2,3)/.08^2);
    shape = log(1+((gap-spacing)/1.25).^2);
    gain = 2.5-shape-.8*color;
    gain(~valid) = -1;
    total = cumsum(gain,2)*(depth(2)-depth(1))/pitch;
    cost(:,j) = -max(total(:,depth>.45*pitch),[],2);
end
id = ceil((1:m)'/4);
cost(shift<.24*pitch | id==id.') = inf;
% Compare to the next available neighbor in each direction.
row = mink(cost,2,2);
column = mink(cost,2,1);
runner = row(:,2)+column(2,:);
runner(~isfinite(runner)) = 0;
cost = cost-.35*runner;
end
