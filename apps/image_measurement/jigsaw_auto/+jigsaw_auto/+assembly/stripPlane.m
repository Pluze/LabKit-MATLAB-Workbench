function result = stripPlane(cuts)
% Use the common uncut page height to constrain perspective. Widths and
% rotations may differ. Never stretch a source independently to fit a seam.
result = [];
n = numel(cuts.images);
if n<4
    return
end
if isempty(cuts.frame)
    % Allow the same two-pixel crop uncertainty at each page end as
    % along the knife. Keep the common rows, never rescale one strip.
    heights = cellfun(@(a) size(a,1),cuts.masks);
    widths = cellfun(@(a) size(a,2),cuts.masks);
    height = min(heights);
    % A cross-cut machine can also leave chips of nearly equal height.
    % Compare the proposed page aspect to the strips' own elongation.
    % If even two stacked rows would be more elongated, the individual
    % pieces cannot support a common uncut page height.
    rowTooLong = sum(widths)/height>2*height/median(widths);
    if max(heights)-height>4 || min(widths)<6 || height<4*max(widths) || rowTooLong
        return
    end
    pages = cell(1,n);
    for k=1:n
        mask = cuts.masks{k};
        if ~all(mask(:))
            return
        end
        pages{k} = labkit.image.im2double(cuts.images{k}(1:height,:,:));
    end
    trace = {};
    if isfield(cuts,'stripEdges') && numel(cuts.stripEdges)==n
        trace = cuts.stripEdges;
    end
    path = jigsaw_auto.assembly.scanEvidence(pages,widths,trace);
    result = jigsaw_auto.assembly.stripLayout(pages,{},path,zeros(0,2),zeros(0,2));
    return
end
mid = (fliplr(cuts.frame)+1)/2;
origin = complex(mid(1),mid(2));
points = cell(1,n);
ends = zeros(n,2);
spread = zeros(n,1);
neutral = true;
for k=1:n
    [y,x] = find(cuts.masks{k});
    points{k} = complex(x+cuts.origins(k,2)-1,y+cuts.origins(k,3)-1)-origin;
    [center,unit,height,width] = stripAxis(points{k});
    % A corner or a stair step can add a pixel on either side. Measure
    % compactness against the width inferred from the second moment
    % of a rectangular strip, while testing elongation on the full span.
    across = imag(points{k}*conj(unit));
    breadth = sqrt(12*var(across,1)+1);
    if height<4*width || numel(across)<2*breadth*height/3
        return
    end
    ends(k,:) = center+[-1 1]*unit*height/2;
    spread(k) = real((mean(points{k})-center)/unit)/height;
    chroma = max(cuts.images{k},[],3)-min(cuts.images{k},[],3);
    neutral = neutral && mean(double(chroma(cuts.masks{k})))<.025*255;
end
if neutral
    spread = [];
end
tilt = equalLengths(ends/max(cuts.frame),spread);
% A diagonal step through a printed character can be eight-connected
% on the sensor but open on the rectified grid. Close a two-pixel
% crack within that crop only, keeping other strips out of the repair.
bodies = cuts.masks;
for k=1:n
    if isempty(jigsaw_auto.assembly.connectedCut(bodies{k}))
        bodies{k} = jigsaw_auto.pixels.closeMask(bodies{k},ones(5));
    end
end
[tiles,masks,~,anchor] = jigsaw_auto.assembly.rectifyCuts( ...
    cuts.images,bodies,cuts.origins,cuts.frame,tilt);
if isempty(masks)
    return
end
centers = zeros(1,n);
units = centers;
heights = centers;
widths = centers;
% Fit the cuts before rasterization. The projected area has an
% inverse-cube Jacobian. Dividing by the full page height estimates
% width without including one stair step on each side of the strip.
angle = norm(tilt)*pi/180;
direction = complex(tilt(1),tilt(2))/max(eps,norm(tilt));
stretch = 1/cos(angle);
slope = direction*tan(angle)/max(cuts.frame);
metric = 2/(1+stretch);
shear = direction^2*(1-metric);
for k=1:n
    z = points{k};
    scale = 1./(1+real(z*conj(slope)));
    flat = (z+direction*(stretch-1)*real(z*conj(direction))).*scale;
    [centers(k),axis,heights(k)] = stripAxis(flat);
    units(k) = -1i*axis;
    widths(k) = stretch*sum(scale.^3)/heights(k);
    tiles{k} = labkit.image.im2double(tiles{k});
end
height = round(median(heights));
% Reject short scraps and partial pages before comparing full-length edges.
if neutral
    uncertain = max(abs(heights-height))>.08*height;
else
    % The common length must be resolved on most pieces. A few can
    % have incomplete support at the tips, but not most of the page missing.
    [height,support] = cutLength(heights);
    uncertain = support<n/3 || max(abs(heights-height))>height/3;
end
if uncertain
    return
end
samples = cell(1,n);
photo = labkit.image.im2double(cuts.photo);
plane = struct('metric',metric,'shear',shear,'slope',slope,'origin',origin);
if ~neutral
    [centers,heights] = sharedEnds(photo,plane,centers,units,widths,heights);
end
repetitions = 1+3*~neutral;
for repetition=1:repetitions
    [centers,units,widths,heights,trace] = jigsaw_auto.assembly.stripEdges( ...
        photo,plane,centers,units,widths,heights,neutral);
end
if ~neutral
    % Fit the two tips together after the long edges have settled.
    [centers,heights] = sharedEnds(photo,plane,centers,units,widths,heights);
    % Wavering by less than the quantization variance of two independent
    % pixel boundaries (one twelfth each) cannot establish uneven cuts.
    % Pool unresolved widths and keep the excess physical variance.
    weight = min(1,(1/6)/max(eps,var(widths)));
    widths = widths+weight*(mean(widths)-widths);
end
height = round(median(heights));
% At least two interior samples in addition to the two rims.
if min(round(widths))<4
    return
end
for k=1:n
    % Sample directly from the camera. The first and last samples
    % lie half a sensor pixel inside the measured cut.
    width = round(widths(k));
    along = linspace(1-widths(k),widths(k)-1,width)/2;
    if ~neutral
        along = sign(along).*min(abs(along),widths(k)/2-1.5);
    end
    % The page length rescales the row coordinates only. The two
    % lateral cut positions are measured in the rectified plane.
    y = ((1:height).'-(height+1)/2)*(heights(k)/height);
    z = centers(k)+units(k)*(along+1i*y);
    units(k) = units(k)*heights(k)/height;
    source = jigsaw_auto.assembly.projectPhoto(metric*z,shear,slope)+origin;
    sample = jigsaw_auto.assembly.samplePhoto(photo,source);
    centers(k) = centers(k)-anchor(k)+(1+1i);
    samples{k} = sample;

end
% Lift the sampled edge matches back to the original rectified pixels.
if neutral
    path = jigsaw_auto.assembly.stripEvidence(samples,widths./abs(units));
else
    path = jigsaw_auto.assembly.pictureStrips(samples,widths./abs(units),trace);
    path.tableCenter = centers+anchor-(1+1i);
end
    if isempty(path)
        error("jigsaw_auto:NoFit","No print or shading on these strips. Check the cuts.");
    end
    if path.paper
        % The measured lines delimit the paper even where a dark
        % character blends into the desk. Keep the original foreground
        % for review and the fitted support in the rectified tiles.
        for k=1:n
            [h,w] = size(masks{k});
            local = ((1:w)+1i*(1:h).'-centers(k))/units(k);
            masks{k} = abs(real(local))<=path.spacing(k)/2 & abs(imag(local))<=height/2;
        end
    end
    path.samples = samples;
    path.axis = units;
    path.center = centers;
    result = jigsaw_auto.assembly.stripLayout(tiles,masks,path,zeros(0,2),zeros(0,2));
    result.tilt = tilt;
end

function [center,support] = cutLength(lengths)
% A missing tip biases a measured strip short. Seek a common length
% supported by many independent strips within one percent, before
% asking which observed tips could span that interval.
q = lengths(:);
scale = median(q)/100;
w = 1./(1+((q-q.')/scale).^2);
support = sum(w);
[support,k] = max(support);
center = q(k);
for pass=1:2
    weights = 1./(1+((q-center)/scale).^2);
    center = sum(weights.*q)/sum(weights);
end
end

function [center,height] = sharedEnds(rgb,plane,center,axis,width,height)
% Fit the two tips jointly. When glare interrupts a cut, using the
% outermost colored row on each side can shorten the strip by many pixels.
common = cutLength(height);
% A common scale should override an individual tip only beyond
% the blur of both ends and the group scatter under this projection.
deviation = abs(height-common);
short = deviation>max(2,3*median(deviation));
for k=find(short)
    radius = ceil(abs(height(k)-common)/2)+8;
    shift = (-radius:.5:radius).';
    cross = width(k)*axis(k)*linspace(-.3,.3,7);
    signal = zeros(numel(shift),2);
    for side=1:2
        normal = (2*side-3)*1i*axis(k);
        line = center(k)+cross+1i*axis(k)*shift+normal*common/2;
        depth = [-2 2];
        rays = jigsaw_auto.assembly.projectPhoto(plane.metric*(line(:)+normal*depth), ...
            plane.shear,plane.slope)+plane.origin;
        colors = jigsaw_auto.assembly.samplePhoto(rgb,rays);
        contrast = sqrt(mean(diff(colors,1,2).^2,3));
        signal(:,side) = median(reshape(contrast,size(line)),2);
    end
    % Both tips should meet a material transition. A strong interior
    % stroke alone gives weak evidence about the length of the page.
    joint = sum(log(signal+3/255),2);
    [~,pick] = max(joint);
    neighborhood = abs(shift-shift(pick))<=1;
    mass = exp(3*joint).*neighborhood;
    center(k) = center(k)+1i*axis(k)*sum(shift.*mass)/sum(mass);
    height(k) = common;
end
end

function [center,unit,height,width] = stripAxis(z)
% The argument of the second central moment is twice the principal angle.
unit = exp(.5i*angle(sum((z-mean(z)).^2)));
p = z*conj(unit);
lo = complex(min(real(p)),min(imag(p)));
hi = complex(max(real(p)),max(imag(p)));
center = unit*(hi+lo)/2;
height = real(hi-lo)+1;
width = imag(hi-lo)+1;
end

function tilt = equalLengths(ends,spread)
% Compare projected endpoints in the normalized pinhole frame.
tilt = [0 0];
best = inf;
for step=[10 2 .4]
    [x,y] = meshgrid(-4:4);
    trials = tilt+step*[x(:) y(:)];
    for j=1:size(trials,1)
        degrees = norm(trials(j,:));
        if degrees>40
            continue
        end
        axis = complex(trials(j,1),trials(j,2))/max(eps,degrees);
        slope = degrees*pi/180;
        along = real(ends*conj(axis));
        flat = (ends+(1/cos(slope)-1)*along*axis)./(1+tan(slope)*along);
        lengths = abs(flat(:,2)-flat(:,1));
        if isempty(spread)
            error = mean(abs(lengths/median(lengths)-1));
        else
            % Truncated tips primarily shorten the measurement. Start
            % above the median, then fit a common length with soft
            % rejection beyond two percent (one percent per end).
            scale = jigsaw_auto.assembly.qtl(lengths,.7);
            tolerance = .02;
            for pass=1:3
                weight = 1./(1+((lengths/scale-1)/tolerance).^2);
                scale = sum(weight.*lengths)/sum(weight);
            end
            error = tolerance*mean(log(1+((lengths/scale-1)/tolerance).^2));
            % The width of a projected strip changes linearly along its
            % length. Its normalized center of mass shifts by the change
            % in width divided by twelve times the mean width.
            taper = tan(slope)*(along(:,2)-along(:,1))./(1+tan(slope)*mean(along,2));
            error = error+mean(abs(taper/12-spread));
        end
        if error<best
            best = error;
            tilt = trials(j,:);
        end
    end
end
end
