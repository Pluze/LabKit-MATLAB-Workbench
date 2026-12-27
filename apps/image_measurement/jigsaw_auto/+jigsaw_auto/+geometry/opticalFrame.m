function [centers,transforms,scale] = opticalFrame(image,sheet,geometry,pitch)
% A broken mask can move a shoulder or rotate the entire body. Use
% the common camera metric to look for parallel boundaries in the
% photograph. The central tab and the corners do not vote for a line.
centers = geometry.centers;
transforms = geometry.transforms;
scale = geometry.scale;
mask = sheet.mask;
field = jigsaw_auto.geometry.planeFit(centers,transforms,scale,zeros(size(scale)));
edges = gradientTensor(image);
% A printed stripe can be stronger than the outline. Use the observed
% silhouette for the coarse template only, so a displaced mask cannot
% dictate the final subpixel location of the optical edge.
paper = jigsaw_auto.pixels.gaussian(single(mask),1);
dx = conv2(paper,[1 0 -1],'same');
dy = conv2(paper,[1;0;-1],'same');
coarse = {edges{1}+4*dx.^2,edges{2}+4*dy.^2,edges{3}+8*dx.*dy};
for k=1:size(centers,1)
    span = pitch*scale(k);
    basis = span*field(:,:,k);
    center = centers(k,1:2).';
    % Quarter turns are equivalent until assembly. Cover one period,
    % then sample below a pixel around the best pair of axes.
    [center,axes] = locate(coarse,edges,paper,center,basis,5);
    transforms(:,:,k) = axes/span;
    centers(k,:) = [center.' atan2(axes(2,1),axes(1,1))];
end
if ~isempty(sheet.housing)
    mask = mask | sheet.housing;
end
[centers,transforms,scale] = inspectPatches(image,edges,mask,sheet.residual,centers,transforms,scale,pitch);
end

function edges = gradientTensor(image)
% Contrast perpendicular to the proposed shoulder, with a ten-level
% sensor floor. Compress specular transitions before pooling the rays.
dims = size(image,[1 2]);
xx = zeros(dims,'single');
yy = xx;
xy = xx;
for c=1:3
    light = jigsaw_auto.pixels.gaussian(single(image(:,:,c)),.75);
    dx = conv2(light,[1 0 -1],'same');
    dy = conv2(light,[1;0;-1],'same');
    xx = xx+dx.^2;
    yy = yy+dy.^2;
    xy = xy+dx.*dy;
end
power = xx+yy;
gain = log1p(power/(3*10^2))./max(1,power);
edges = {xx.*gain,yy.*gain,2*xy.*gain};
end

function [location,axes] = locate(coarse,edges,paper,center,basis,radius)
% A clipped body can move the centroid by a quarter pitch. Move all
% four shoulders together: separate votes on two axes can follow a
% straight line in the table instead of the cut. Each pair of flanks
% slides over the same samples, at one twentieth of a pitch per step.
angles = (-45:3:42)*pi/180;
if isempty(paper)
    % A directional peak locates the quadrant within two 7.5 degree bins.
    angles = (-15:3:15)*pi/180;
end
offset = -radius:radius;
wing = 6:9;
range = -(radius+max(wing)):(radius+max(wing));
[t,n] = meshgrid(range/20,.5+offset/20);
% A curved tab can mimic a corner 45 degrees away. A straight
% shoulder has a preferred normal. Weight each vote by the fraction
% of its power in that direction. Isotropic texture gets half a vote.
[value,across] = oriented(coarse,center,basis,angles,t,n);
value = value.^2./max(eps,value+across);
count = numel(offset);
value = reshape(value,count,[],4,numel(angles));
prefix = cumsum(value,2);
left = prefix(:,numel(wing),:,:);
totals = prefix(:,numel(wing)+1:end,:,:)-prefix(:,1:end-numel(wing),:,:);
a = cat(2,left,totals(:,1:count-1,:,:))/numel(wing);
b = totals(:,end-count+1:end,:,:)/numel(wing);
% Two supported ends carry more evidence than one strong highlight.
support = (.5*(a+b)-.225*abs(a-b)).^.8;
[x,y] = meshgrid(offset/20);
score = zeros(count,count,numel(angles));
for side=1:4
    face = reshape(support(:,:,side,:),size(score));
    score = score+rot90(face,1-side);
end
% A third of a pitch costs one unit of compressed edge contrast.
score = score-9*(x.^2+y.^2);
% Keep distinct local maxima until all four shoulders have been
% sampled at the optical resolution. Two coarse cells fit in one
% fine search window. Angles wrap every quarter turn.
best = -inf;
location = center;
axes = basis;
for trial=1:3
    [~,index] = max(score(:));
    [point,k] = ind2sub([count^2 numel(angles)],index);
    angle = angles(k);
    frame = basis*[cos(angle) -sin(angle);sin(angle) cos(angle)];
    guess = center+frame*[x(point);y(point)];
    [candidate,matrix,quality] = align(edges,guess,frame);
    % A bright printed rule can outscore a shoulder. The flank must
    % cross from paper to background, away from the tab and corners.
    crossing = 0;
    if ~isempty(paper)
        crossing = silhouette(paper,candidate,matrix);
    end
    % The coarse maximum nominated this pose. Count only the optical
    % evidence and the independently measured foreground in the fit.
    quality = quality+crossing;
    if quality>best
        best = quality;
        location = candidate;
        axes = matrix;
    end
    nearby = (x-x(point)).^2+(y-y(point)).^2<.08^2;
    close = abs(sin(2*(angles-angle)))<sin(13*pi/180);
    score(nearby & reshape(close,1,1,[])) = -inf;
end
end

function score = silhouette(paper,center,frame)
% Sample the four corners at least a twentieth of a pitch from the
% edge. A unit crossing contributes one vote per visible side.
x = [.28 .33 .38 .43];
[along,out] = meshgrid([x -x],[.43 .57]);
u = [along -out -along out];
v = [out along -out -along];
xx = center(1)+frame(1,1)*u+frame(1,2)*v;
yy = center(2)+frame(2,1)*u+frame(2,2)*v;
alpha = interp2(paper,xx,yy,'linear',0);
score = 4*mean(double(alpha(1,:)-alpha(2,:)));
end

function [value,across] = oriented(edges,center,basis,angles,t,n)
phase = reshape(angles+(0:3).'*(pi/2),1,[]);
along = basis*[cos(phase);sin(phase)];
out = basis*[-sin(phase);cos(phase)];
x = center(1)+t(:)*along(1,:)+n(:)*out(1,:);
y = center(2)+t(:)*along(2,:)+n(:)*out(2,:);
value = zeros(size(x));
across = zeros(size(x));
form = [out(1,:).^2;out(2,:).^2;prod(out,1)]./sum(out.^2,1);
for k=1:3
    rays = interp2(edges{k},x,y,'linear',0);
    value = value+double(rays).*form(k,:);
    if k<=2
        across = across+double(rays);
    end
end
across = max(0,across-value);
value = max(0,value);
end

function [center,axes,quality] = align(edges,center,basis)
% Subpixel fit of four directed sides around the common template.
angles = (-3:.5:3)*pi/180;
pitch = sqrt(det(basis));
step = .75;
limit = ceil(.078*pitch/step);
offset = (-limit:limit).'*step;
flank = linspace(.27,.45,7);
[t,n] = meshgrid([flank -flank],.5+offset/pitch);
[rays,across] = oriented(edges,center,basis,angles,t,n);
% The normal gradient locates the edge. Judge its direction after
% the fit so a corner cannot move the estimated line into blank space.
flankMean = @(samples) reshape(mean(reshape(samples,numel(offset),[],size(samples,2)),2),numel(offset),[]);
value = flankMean(rays);
% Penalize uncertain displacement softly. Opposite edges can move
% together more easily than they can change the local pitch.
tolerance = .045*pitch;
score = value-.09*(offset/tolerance).^2;
[peak,index] = max(score,[],1);
at = index+(0:size(value,2)-1)*numel(offset);
lo = score(at-(index>1));
hi = score(at+(index<numel(offset)));
fraction = .5*(hi-lo)./max(1e-6,2*peak-lo-hi);
shift = reshape(reshape(offset(index),1,[])+fraction*step,4,[]);
bias = (shift(1:2,:)+shift(3:4,:))/2;
rank = sum(reshape(peak,4,[]),1)-.2*sum((bias/tolerance).^2,1);
[quality,best] = max(rank);
transverse = flankMean(across);
penalty = sum(reshape(transverse(at),4,[]),1);
quality = quality-penalty(best);
angle = angles(best);
axes = basis*[cos(angle) -sin(angle);sin(angle) cos(angle)];
move = (shift(1:2,best)-shift(3:4,best))/2;
center = center+axes*[-move(2);move(1)]/pitch;
axes = axes*diag(1+2*bias([2 1],best)/pitch);
end

function [centers,transforms,scale] = inspectPatches(image,edges,mask,residual,centers,transforms,scale,pitch)
% Estimate a basis even at a location with no segmented body. Remove
% individual rotations before fitting the variation in magnification.
count = numel(scale);
metric = zeros(count,4);
for k=1:count
    [u,s,~] = svd(transforms(:,:,k)*scale(k));
    metric(k,:) = reshape(u*s*u.',1,4);
end
dims = max(size(mask));
design = [ones(count,1) centers(:,1:2)/dims];
prior = diag([0 .01 .01]);
model = ((design.'*design+prior)\(design.'*metric))*pitch;
[peaks,angles,strength] = jigsaw_auto.geometry.bodyVotes(edges,model,pitch);
if isempty(peaks)
    return
end
% Associate peaks inside an observed body first. A shed fragment of
% ink may be only a quarter as strong as a typical complete piece.
gap = hypot(centers(:,1)-peaks(:,1).',centers(:,2)-peaks(:,2).');
[height,nearest] = max((gap<.45*pitch).*strength.',[],2);
free = find(min(gap,[],1).'>.75*pitch & strength>=median(height)/4 & ...
    min([peaks fliplr(size(mask))-peaks],[],2)>.45*pitch);
[~,order] = sort(strength(free),'descend');
pick = [nearest;free(order(1:min(48,end)))];
[u,v] = meshgrid(-.4:.05:.4);
core = [u(:).';v(:).'];
blocked = ~residual;
for j=1:numel(pick)
    if j<=count
        points = centers(j,1:2).'+pitch*scale(j)*transforms(:,:,j)*core;
        if height(j)==0 || mean(occupied(mask,points))>.85
            continue
        end
    end
    k = pick(j);
    point = peaks(k,:).';
    basis = reshape([1 point.'/dims]*model,2,2);
    if det(basis)<=0
        continue
    end
    angle = angles(k);
    basis = basis*[cos(angle) -sin(angle);sin(angle) cos(angle)];
    % A peak may move by a flank width during alignment. Discard
    % unobserved locations before the finer optical fit.
    if j>count && (isempty(residual) || all(occupied(blocked,point+basis*core)))
        continue
    end
    % A displacement along a flank can have nearly the same vote as
    % a centered patch. Compare the directional peak and the fit to
    % all four corners against the independent exterior samples.
    [center,axes] = align(edges,point,basis);
    score = shoulderSupport(image,mask,edges,center,axes,sqrt(det(axes)));
    [other,frame] = locate(edges,edges,[],point,basis,3);
    rival = shoulderSupport(image,mask,edges,other,frame,sqrt(det(frame)));
    if rival>score
        center = other;
        axes = frame;
        score = rival;
    end
    span = sqrt(det(axes));
    if score<.8
        continue
    end
    destination = j;
    if j>count
        % A few parallel grain lines between two pieces can imitate
        % four shoulders. At the fitted pose, most of the interior must
        % be unclaimed foreground and none may reuse an observed body.
        points = center+axes*core;
        if mean(occupied(blocked,points))>=.5 || any(occupied(mask,points)) || ...
                any(sum((centers(:,1:2)-center.').^2,2)<(.8*span)^2)
            continue
        end
        destination = numel(scale)+1;
    elseif norm(centers(j,1:2)-center.')<span/8
        % Keep the mask fit unless clipped ink displaced the body
        % by the radius of a typical tab.
        continue
    end
    centers(destination,:) = [center.' atan2(axes(2,1),axes(1,1))];
    transforms(:,:,destination) = axes/span;
    scale(destination,1) = span/pitch;
end
end

function value = occupied(mask,points)
x = round(points(1,:));
y = round(points(2,:));
value = x<1 | y<1 | x>size(mask,2) | y>size(mask,1);
value(~value) = mask(y(~value)+(x(~value)-1)*size(mask,1));
end

function fraction = shoulderSupport(image,mask,edges,center,frame,span)
% Measure the peak on independent flank samples against the shoulders'
% immediate surroundings and the perpendicular gradient. Most rays
% must carry a directional peak, even across low-contrast print.
flank = linspace(.255,.455,14);
offset = [-5 -3 -1 0 1 3 5];
[t,n] = meshgrid([flank -flank],.5+offset/span);
[rays,across] = oriented(edges,center,frame,0,t,n);
rays = reshape(rays,numel(offset),[]);
across = reshape(across,numel(offset),[]);
peak = max(rays(3:5,:),[],1);
background = mean(rays([1 2 6 7],:),1);
% On the logarithmic sensor scale .15 is about a four-level change.
evidence = peak>.15 & peak>2*background & peak>max(across(3:5,:),[],1);
% A table seam and two grain lines can mimic three perfect edges.
% Require a quarter of one flank on each side and half the rays overall.
fraction = mean(evidence);
if fraction<.5 || any(mean(reshape(evidence,[],4),1)<1/8)
    fraction = 0;
    return
end
% Check for a change of material. Compare the inner 80% of the body
% with a ring outside both shoulders, clear of the tab and the shadow.
[u,v] = meshgrid(-.4:.05:.4);
[x,y] = meshgrid([flank -flank],[.55 .6 .65]);
rim = [x(:).' -y(:).' -x(:).' y(:).';y(:).' x(:).' -y(:).' -x(:).'];
% If a full side's worth of the reference ring belongs to other
% pieces, their edges can supply the missing shoulders on bare wood.
oneSide = 1/4;
if mean(occupied(mask,frame*rim+center))>=oneSide
    fraction = 0;
    return
end
points = frame*[[u(:).';v(:).'] rim]+center;
pixels = zeros(size(points,2),3);
x = max(1,floor(min(points(1,:)))):min(size(image,2),ceil(max(points(1,:))));
y = max(1,floor(min(points(2,:)))):min(size(image,1),ceil(max(points(2,:))));
for c=1:3
    pixels(:,c) = interp2(single(image(y,x,c)),points(1,:)-x(1)+1,points(2,:)-y(1)+1,'linear',0);
end
% Whiten from the local background. A two-level sensor floor keeps
% the distance defined on a perfectly uniform mat.
inner = numel(u);
pixels = pixels-median(pixels(inner+1:end,:),1);
outer = pixels(inner+1:end,:);
metric = outer.'*outer/size(outer,1)+2^2*eye(3);
distance = sum((pixels/metric).*pixels,2);
% On bare wood the interior wins half the comparisons by chance.
% Only excess separation can explain a lost part of the outline.
wins = mean(distance(1:inner)>distance(inner+1:end).','all');
fraction = fraction+(1-fraction)*max(0,2*wins-1);
end
