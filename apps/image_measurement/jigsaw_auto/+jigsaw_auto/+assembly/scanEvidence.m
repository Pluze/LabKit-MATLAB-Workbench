function path = scanEvidence(pages,width,trace)
% Use all available evidence from the printed surface and the
% cut geometry on a scanner mat. Measure these in their original sensor grid.
n = numel(pages);
height = size(pages{1},1);
inks = cellfun(@paperInk,pages,UniformOutput=false);
state = jigsaw_auto.assembly.stripDirection(inks);
flip = [n+1:2*n 1:n];
id = [1:n 1:n];
self = id==id.';
profile = zeros(height,2*n);
if ~isempty(trace)
    for k=1:n
        profile(:,k) = trace{k}(1:height,2);
        profile(:,k+n) = flipud(trace{k}(1:height,1));
    end
end
% Two bands, a four-pixel uncertainty interval and a center sample
% must fit inside the narrowest strip for the continuous model.
depth = min(12,floor((min(width)-7)/2));
if any(profile(:))
    % A real knife leaves complementary bends. Average adjacent octaves
    % to suppress sensor grain and slow rotation of the sheet.
    shape = zeros(2*n);
    for scale=median(width)*[1 2]
        rough = movmean(profile,max(1,round(scale/6)),1)-movmean(profile,round(2.5*scale),1);
        rough = rough-mean(rough,1);
        rough = rough./max(.1*sqrt(height),sqrt(sum(rough.^2,1)));
        shape = shape+.5*rough.'*flipud(rough(:,flip));
    end
    % The scanner mat can hide the first two columns. Estimate the
    % continuation of ink across this gap from intact paper.
    if depth>=4
        [cost,margin] = strokeCost(inks,depth,2,flip,state,self);
        source = "Stroke spacing";
    end
    % Require stronger peaks than the expected extreme of 2n independent
    % unit Gaussian distractors before accepting physical interlock.
    if separation(shape,self)>sqrt(2*log(2*n))
        if depth>=4 && any(cost(:))
            % One vote per geometric scale and one for ink. The same
            % mixture at the two page ends preserves the path objective.
            cost = (2*(1+shape)+cost)/3;
            margin = (2*paperMargin(inks)+margin)/3;
            source = "Cuts and ink";
        else
            cost = 1+shape;
            margin = paperMargin(inks);
            source = "Cut profiles";
        end
    elseif depth<4
        error("jigsaw_auto:NoFit","Too little printed area. Scan wider strips or crop the backing.");
    end
else
    intact = intactPixels(inks,self);
    maxInset = min(2,floor((min(width)-4)/2));
    if intact
        maxInset = 0;
    end
    [cost,margin] = printTransitions(inks,maxInset,flip);
    source = "Ink transitions";
    if ~intact && depth>=4
        % Keep continuous variation that three-bit bins cannot resolve.
        % One spread among unrelated edges has equal weight in both
        % models. Use measured column activity for the two page ends.
        strokes = strokeCost(inks,depth,1,flip,state,self);
        spread = std(strokes(~self),1);
        variation = std(cost(~self),1);
        if min(variation,spread)>eps
            cost = .5*(cost/variation+strokes/spread);
            margin = paperMargin(inks);
        end
    end
end
% One unit in the stored single-precision raster defines the comparison
% grid. Sum on a binary grid so interchangeable paper margins remain
% exactly tied under row reductions and along the complete chain.
units = 2^24;
cost = round(units*cost)/units;
margin = round(units*margin)/units;
observed = cost(~self);
if max(observed)==min(observed)
    error("jigsaw_auto:NoFit","No usable ink or cut profile. Include the paper edges or choose printed strips.");
end
blank = cellfun(@(x) ~any(x(:)),inks) & ~any(profile(:,1:n),1) & ~any(profile(:,n+1:end),1);
path = struct('width',width,'height',height,'spacing',width,'state',state, ...
    'cost',cost,'margin',margin,'source',source,'blank',blank, ...
    'baseline',jigsaw_auto.assembly.baselineVotes(inks,width,height));
end

function ink = paperInk(page)
% A scanner measures reflectance relative to its local paper white.
% For a Gaussian blank the 90th and 97.5th percentiles differ by
% .68 standard deviations. Use their median over columns to reject
% exposure changes and sensor grain without amplifying faint paper.
level = mean(page,3);
ink = 1-level;
h = size(level,1);
sorted = sort(level,1);
upper = sorted(ceil(.975*h),:);
light = sorted(ceil(.9*h),:);
noise = median(upper-light)/.68;
if median(light)<.8 || noise>.03 || (noise==0 && all(light==1))
    return
end
% Keep a four-deviation reserve below the mean of bare paper.
base = max(.8,light-(1.28+4)*noise);
ink = max(0,1-level./base);
end

function intact = intactPixels(inks,self)
% A directly sliced raster preserves single-column prediction across
% the boundary. Require a majority of edges to remove at least half
% the energy expected for independent borders before assuming no gap.
n = numel(inks);
outer = zeros(size(inks{1},1),2*n);
inner = outer;
for k=1:n
    ink = inks{k};
    outer(:,k) = ink(:,end);
    outer(:,k+n) = flipud(ink(:,1));
    inner(:,k) = ink(:,end-1);
    inner(:,k+n) = flipud(ink(:,2));
end
prediction = 2*outer-inner;
energy = sum(prediction.^2+outer.^2,1);
overlap = prediction.'*flipud(outer);
fraction = 2*(overlap+overlap.')./max(eps,energy.'+energy);
fraction(self) = -inf;
intact = median(max(fraction,[],1))>.5;
end

function [cost,margin] = printTransitions(inks,maxInset,flip)
% Estimate the likelihood of a join using uncut columns in this document.
% A side is two consecutive samples of three-bit ink coverage. Compare
% the observed joint frequency against independent draws of the sides.
n = numel(inks);
height = size(inks{1},1);
levels = 8;
states = levels^2;
code = cell(1,n);
% The square root retains faint strokes. One pixel of vertical smoothing
% reduces row jitter without smearing transitions across the cut.
rows = [4:-1:1 1:height height:-1:height-3];
filter = exp(-.5*(-4:4).'.^2);
for k=1:n
    paper = inks{k};
    coverage = conv2(paper(rows,:),filter/sum(filter),'valid');
    code{k} = round((levels-1)*sqrt(max(0,coverage)));
end
% Compare the outermost samples and up to two deeper readings for
% partially cropped edges. Match each to the same spacing on intact ink.
side = zeros(height,2*n);
cost = zeros(2*n);
margin = zeros(1,2*n);
for inset=0:maxInset
    counts = zeros(states^2,1);
    gap = 2+2*inset;
    for k=1:n
        bins = code{k};
        a = levels*bins(:,2:end)+bins(:,1:end-1);
        b = levels*bins(:,1:end-1)+bins(:,2:end);
        index = 1+a(:,1:end-gap)+states*b(:,gap+1:end);
        counts = counts+accumarray(index(:),1,[states^2 1]);
        side(:,k) = a(:,end-inset);
        side(:,k+n) = flipud(b(:,1+inset));
    end
    joint = reshape(counts,states,states);
    joint = joint+joint.';
    support = 1+sum(joint,1);
    gain = log(1+sum(joint(:))*joint./(support.'*support));
    loss = max(gain(:))-gain;
    opposite = states*flipud(side(:,flip));
    for k=1:2*n
        cost(k,:) = cost(k,:)+mean(loss(1+side(:,k)+opposite),1);
    end
    % A free page edge meets a white margin, the all-zero ink state.
    margin = margin+mean(loss(1+side),1);
end
cost = (cost+cost(flip,flip).')/(2*(maxInset+1));
margin = margin/(maxInset+1);
end

function margin = paperMargin(inks)
% An unprinted edge is a possible page end. Two printed edges exposed
% outside cost one unrelated join. Skip two pixels of scanner shadow.
n = numel(inks);
activity = zeros(1,2*n);
for k=1:n
    ink = inks{k};
    depth = min(8,floor(size(ink,2)/2));
    activity(k) = std(mean(ink(:,end-depth+1:end-2),2),1);
    activity(k+n) = std(mean(ink(:,3:depth),2),1);
end
margin = .5*min(1,activity/max(eps,median(activity)));
end

function [cost,margin] = strokeCost(inks,depth,inset,flip,state,self)
% Learn the ink covariance on uncut paper. Square-root ink retains
% faint stroke endings while limiting the influence of heavy rules.
n = numel(inks);
height = size(inks{1},1);
widths = cellfun(@(a) size(a,2),inks);
radius = min(20,floor((min(widths)-3)/2));
reverse = state>n;
template = zeros(height,1);
sides = zeros(height,depth,2*n);
core = zeros(height,2*radius+1,n);
for k=1:n
    ink = conv2(sqrt(max(0,inks{k})),[1;4;6;4;1]/16,'same');
    ink = ink-mean(ink,1);
    mid = ceil(widths(k)/2);
    core(:,:,k) = ink(:,mid-radius:mid+radius);
    sides(:,:,k) = ink(:,end:-1:end-depth+1);
    sides(:,:,k+n) = flipud(ink(:,1:depth));
    rows = mean(core(:,:,k),2);
    if reverse(k)
        rows = flipud(rows);
    end
    template = template+rows;
end
% A page shares text baselines, but a margin may have no ink at all.
% Remove only the fitted contribution of the common line profile,
% with equal prior weight on an absent and a shared baseline.
template = template/max(eps,norm(template));
moment = zeros(2*radius+1);
for k=1:n
    base = template;
    if reverse(k)
        base = flipud(base);
    end
    strip = core(:,:,k)-.5*base*(base.'*core(:,:,k));
    moment = moment+strip.'*strip;
    sides(:,:,k) = sides(:,:,k)-.5*base*(base.'*sides(:,:,k));
    base = flipud(base);
    sides(:,:,k+n) = sides(:,:,k+n)-.5*base*(base.'*sides(:,:,k+n));
end
% A 4% contrast floor avoids amplifying scanner noise on blank paper.
sides = sides(:,inset+1:end,:);
sides = sides./sqrt(mean(sides.^2,1)+.04^2);
width = depth-inset;
cross = jigsaw_auto.assembly.stripProducts(sides,flip);
kernel = zeros(2*radius+1,1);
for offset=0:2*radius
    kernel(offset+1) = mean(diag(moment,offset));
end
index = (1:width).';
within = kernel(abs(index-index.')+1);
% Shrink a noisy empirical covariance halfway toward white ink
% innovations. A blank strip cannot establish an alignment.
precision = (within+max(eps,.5*kernel(1))*eye(width))\eye(width);
best = -inf;
cost = zeros(2*n);
% A two-pixel uncertainty on each cropped edge changes the distance
% between measured strokes. Choose one common phase for the whole scan.
for gap=-2:4
    across = kernel(index+index.'+2*inset+gap);
    model = precision*across*precision;
    trial = -reshape(cross*model(:),2*n,2*n);
    confidence = separation(trial,self);
    if confidence>best
        best = confidence;
        cost = trial;
    end
end
cost = (cost+cost(flip,flip).')/2;
margin = zeros(1,2*n);
if any(cost(:))
    cost = cost/max(abs(cost(:)))+1;
    margin(:) = .5;
end
end

function score = separation(cost,self)
% Use only other physical strips to estimate per-edge uncertainty.
m = size(cost,1);
others = reshape(cost(~self),m-2,m);
score = median((mean(others,1)-min(others,[],1))./max(eps,std(others,1,1)));
end
