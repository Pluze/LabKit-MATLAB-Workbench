function mask = parallelCuts(rgb,ink,x,y)
% Vote along the centers of observed cross sections. A glare band can
% sever every connected silhouette while leaving its cut lines measurable.
mask = [];
[h,w] = size(rgb,[1 2]);
dx = single(rgb(y,x+2,:))-single(rgb(y,x-2,:));
dy = single(rgb(y+2,x,:))-single(rgb(y-2,x,:));
power = mean(dx.^2+dy.^2,3);
vector = mean(complex(dx,dy).^2,3);
% Saturate high contrast so a few printed strokes cannot define the axis.
weight = 1./(power+96^2);
moment = sum(weight.*vector,'all');
if abs(moment)<sum(weight.*power,'all')/6 || abs(moment)<eps
    return
end
transpose = real(moment)<0;
if transpose
    ink = ink.';
    [h,w] = size(ink);
end
stride = 3;
% Ignore up to two missing sensor pixels within a chord.
wide = movmax(ink(1:stride:end,:),3,2);
change = diff([zeros(1,size(wide,1));double(wide.');zeros(1,size(wide,1))],1,1);
[left,k] = find(change>0);
[right,~] = find(change<0);
width = right-left-2;
keep = width>=4 & width<=min(h,w)/9;
if nnz(keep)<h/(2*stride)
    return
end
typical = jigsaw_auto.assembly.qtl(width(keep),.55);
keep = keep & width>typical/3 & width<2*typical;
x = (left(keep)+right(keep)-1)/2;
y = 1+stride*(k(keep)-1);
width = width(keep);
if numel(x)<h/(2*stride)
    return
end
groups = separate(x,y,h,w);
rows = cell(1,max(groups));
for j=1:numel(rows)
    ids = groups==j;
    rows{j} = centers(x(ids),y(ids),width(ids),h,w,typical,stride);
end
lines = vertcat(rows{:});
lengths = lines(:,2)-lines(:,1);
if size(lines,1)<4 || median(lengths)<12*typical || min(lengths)<.5*median(lengths)
    return
end
% A pale end can disappear from the foreground field. Follow both
% fitted edges up to their first sustained loss of contrast.
if transpose
    rgb = permute(rgb,[2 1 3]);
end
lines = followEnds(rgb,lines,median(lengths));
candidate = false(h,w);
for j=1:size(lines,1)
    row = (lines(j,1):lines(j,2)).';
    center = lines(j,3)+row*lines(j,4);
    radius = (lines(j,5)+row*lines(j,6))/2;
    if min(radius)<1.5
        return
    end
    col = max(1,floor(min(center-radius))):min(w,ceil(max(center+radius)));
    body = abs(col-center)<radius;
    crop = candidate(row,col);
    if any(crop & body,'all')
        return
    end
    candidate(row,col) = crop | body;
end
% A convincing field of strips must account for most of the observed
% material without covering substantial regions of exposed table.
if nnz(ink & candidate)<.75*max(nnz(ink),nnz(candidate))
    return
end
mask = candidate;
if transpose
    mask = mask.';
end
end

function lines = followEnds(rgb,lines,span)
[h,w] = size(rgb,[1 2]);
% Calibrate across the exposed rim, with the 9-level floor used for
% the cut field. Both sides must contribute beyond the existing tips.
rim = single(rgb([1:6 h-5:h],:,:));
noise = sqrt(mean((rim(:,3:end,:)-rim(:,1:end-2,:)).^2,'all'));
threshold = max(9,3*noise);
distance = 0:round(span/4);
pixels = reshape(single(rgb),h*w,3);
for tip=1:2
    step = 2*tip-3;
    y = min(h,max(1,lines(:,tip)+step*distance));
    axis = lines(:,3)+lines(:,4).*y;
    half = (lines(:,5)+lines(:,6).*y)/2;
    evidence = zeros(size(y));
    for side=[-1 1]
        edge = round(axis+side*half);
        strength = zeros(size(edge));
        for offset=-3:3
            index = y+h*(min(w-1,max(2,edge+offset))-1);
            diff = pixels(index(:)+h,:)-pixels(index(:)-h,:);
            strength = max(strength,reshape(sqrt(mean(diff.^2,2)),size(edge)));
        end
        evidence = evidence+min(2,strength/threshold);
    end
    stop = movmean(evidence,5,2)<2;
    length = sum(cumprod(~stop,2),2);
    % Working within a three-pixel aperture means a few additional
    % rows cannot distinguish continuation from the end itself.
    extension = (length>5).*max(0,length-1);
    lines(:,tip) = min(h,max(1,lines(:,tip)+step*extension));
end
end

function groups = separate(x,y,h,w)
% Estimate a transverse gap between two rows on a tilted desk. Both
% sides need enough support for an independent line fit.
groups = ones(size(y));
best = .09;
span = max(3,round(h/280));
n = ceil((h+w)/4)+5;
for slope=-.5:.02:.5
    bins = 1+floor((y-slope*(x-w/2)+w/2)/4);
    counts = accumarray(bins,1,[n 1]);
    density = movmean(counts,span);
    fraction = cumsum(counts)/numel(y);
    ratio = density/max(density);
    ratio(fraction<=.2 | fraction>=.8) = inf;
    [value,where] = min(ratio);
    if value<best
        groups = 1+double(bins>where);
        best = value;
    end
end
end

function lines = centers(x,y,width,h,w,typical,stride)
lines = zeros(0,6);
mid = median(y);
range = jigsaw_auto.assembly.qtl(y,.98)-jigsaw_auto.assembly.qtl(y,.02);
if range<8*typical
    return
end
pitch = max(1,typical/11);
slopes = (-.65:1.8*pitch/range:.65).';
bins = round((w+2*h)/pitch)+2;
% Each sampled chord votes for one intercept per slope. Coarse sampling
% locates the peak, then every chord contributes to the subpixel fit.
votes = zeros(numel(slopes),bins);
% Subsample scan lines as a whole. Taking every third chord would
% drop two out of three strips on regularly occupied rows.
sample = find(mod((y-1)/stride,3)==0);
for k=1:40:numel(slopes)
    ids = k:min(numel(slopes),k+39);
    offset = x(sample).'+slopes(ids)*(mid-y(sample).');
    bin = round((offset+h)/pitch)+1+bins*(0:numel(ids)-1).';
    hist = accumarray(bin(:),1,[numel(ids)*bins 1]);
    votes(ids,:) = reshape(hist,bins,[]).';
end
kernel = exp(-.5*((-5:5)/1.35).^2);
votes = conv2(votes,kernel,'same')*stride*3/range;
peak = find(votes==jigsaw_auto.pixels.expand(votes,ones(9,7)) & votes>.18);
[~,order] = sort(votes(peak),'descend');
used = false(size(x));
lines = zeros(numel(peak),6);
count = 0;
for k=1:numel(peak)
    [i,j] = ind2sub(size(votes),peak(order(k)));
    slope = slopes(i);
    center = (j-1)*pitch-h-mid*slope;
    d = x-center-slope*y;
    for pass=1:4
        ids = find(abs(d)<.35*typical & ~used);
        if numel(ids)*stride<.275*range
            break
        end
        weight = 1./(1+(d(ids)/(.14*typical)).^2);
        [center,slope] = fitLine(y(ids),x(ids),weight);
        d = x-center-slope*y;
    end
    ids = ids(abs(d(ids))<=.29*typical);
    if numel(ids)*stride<.275*range
        continue
    end
    z = y(ids);
    % The same line can cross an unrelated mark beyond a paper end.
    % Trim prefixes and suffixes with fewer than one supporting chord
    % per four scans. Intermittent gaps inside a strip are permitted.
    density = .25;
    score = (1:numel(z)).'-density*(z-z(1))/stride;
    [~,finish] = max(score);
    [~,start] = min(score(1:finish));
    ids = ids(start:finish);
    z = y(ids);
    lo = max(1,z(1)-2);
    hi = min(h,z(end)+2);
    if hi-lo<.41*range || numel(ids)*stride<.36*(hi-lo)
        continue
    end
    widths = width(ids);
    weight = 1./(1+(d(ids)/(.14*typical)).^2)./(1+((widths-median(widths))/(.25*typical)).^2);
    [base,taper] = fitLine(z,widths,weight);
    if base+taper*mid<max(4,typical/3)
        continue
    end
    used(abs(d)<.55*typical) = true;
    count = count+1;
    lines(count,:) = [lo hi center slope base taper];
end
lines = lines(1:count,:);
end

function [offset,slope] = fitLine(y,x,weight)
p = weight/sum(weight);
mid = sum(y.*p);
slope = sum((y-mid).*x.*p)/max(eps,sum((y-mid).^2.*p));
offset = sum(x.*p)-mid*slope;
end
