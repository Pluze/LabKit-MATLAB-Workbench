function links = paperContacts(images)
% Each edge points clockwise. Compare long sides and short sides in the
% same physical pixel grid. Short ends can connect entire lines of text.
n = numel(images);
height = cellfun(@(a) size(a,1),images);
width = cellfun(@(a) size(a,2),images);
lengths = [height width height width];
owner = repmat(1:n,1,4);
normal = repelem([1 1i -1 -1i],n);
start = [width+1i width+1i*height 1+1i*height repmat(1+1i,1,n)];
% Adjacent cutters may break paper at different points in the feed
% cycle. The repeating distances among the end scraps reveal the phase.
pitch = mode(max(width,height));
thickness = mode(min(width,height));
long = lengths>2*thickness;
phases = cutPhases(lengths,thickness,pitch,n);
% Rank possible feed cycles by the total confidence of the paired
% edge profiles. End lengths alone can mix page heads with page tails.
ends = unique(lengths(~long));
capacity = numel(unique(lengths))+2*sum(cellfun(@numel,phases));
window = zeros(1,capacity);
matched = true(1,capacity);
tail = false(1,capacity);
cycle = zeros(1,capacity);
count = numel(ends);
window(1:count) = ends;
for j=1:numel(phases)
    overlap = phases{j};
    if isempty(overlap)
        segment = unique(lengths(long));
    else
        % Clockwise edges begin at opposite physical ends. A real
        % overlap meets beginning to beginning or end to end.
        segment = [overlap overlap];
        matched(count+(1:numel(segment))) = false;
        tail(count+numel(overlap)+(1:numel(overlap))) = true;
    end
    idx = count+(1:numel(segment));
    window(idx) = segment;
    cycle(idx) = j;
    count = count+numel(segment);
end
cycle = cycle(1:count);
output = cell(1,count);
for j=1:count
    len = window(j);
    if matched(j)
        ids = find(lengths==len);
    else
        ids = find(long & lengths>=len);
    end
    if numel(ids)<3 || len<4
        continue
    end
    offset = tail(j)*(lengths(ids)-len);
    origin = start(ids)+1i*offset.*normal(ids);
    sides = zeros(len,numel(ids),'single');
    variation = zeros(1,numel(ids));
    for k=1:numel(ids)
        id = ids(k);
        tile = images{owner(id)};
        direction = floor((id-1)/n);
        if direction==0
            edge = tile(:,end:-1:end-1,:);
        elseif direction==1
            edge = permute(tile(end:-1:end-1,end:-1:1,:),[2 1 3]);
        elseif direction==2
            edge = tile(end:-1:1,1:2,:);
        else
            edge = permute(tile(1:2,:,:),[2 1 3]);
        end
        ink = 1-mean(edge(offset(k)+(1:len),:,:),3);
        % Extrapolate from the center of the last pixel to the cut.
        sides(:,k) = ink(:,1)+.5*(ink(:,1)-ink(:,2));
        variation(k) = sum(abs(diff(ink(:,1))));
    end
    % Require variations exceeding three levels on an 8-bit sensor.
    % Uniform margins have no useful landmark, regardless of length.
    varied = std(sides,1,1)>.012;
    ids = ids(varied);
    origin = origin(varied);
    if numel(ids)<3
        continue
    end
    sides = sides(:,varied);
    sides = sides-.5*mean(sides,1);
    sides = sides./sqrt(sum(sides.^2,1));
    [other,loss] = pairSides(sides,owner(ids),variation(varied));
    kept = find(other>0);
    k = kept(owner(ids(kept))<owner(ids(other(kept))));
    a = ids(k);
    b = ids(other(k));
    spin = -normal(a)./normal(b);
    last = origin(other(k))+1i*(len-1)*normal(b);
    move = origin(k)+normal(a)-spin.*last;
    output{j} = [owner(a).' owner(b).' loss(k).' real(spin).' imag(spin).' real(move).' imag(move).'];
end
scores = cellfun(@strength,output);
mass = accumarray(cycle.'+1,scores.',[numel(phases)+1 1]);
[~,best] = max(mass(2:end));
use = cycle==0 | cycle==best;
links = [zeros(0,7);vertcat(output{use})];
end

function score = strength(links)
score = 0;
if ~isempty(links)
    score = sum(1-links(:,3));
end
end

function phases = cutPhases(lengths,thickness,pitch,n)
% Only the pieces across the knife pitch can vote for a terminal cut.
% Use modular differences to include a shift through the next cycle.
width = lengths([n+1:4*n 1:n]);
tips = lengths(abs(width-thickness)<=1 & lengths<pitch-1);
phases = {[]};
if isempty(tips)
    return
end
counts = accumarray(tips.',1,[pitch 1]);
present = find(counts>=max(2,max(counts)/4));
if numel(present)<2
    return
end
gap = mod(present-present.',pitch);
pairs = counts(present)*counts(present).';
votes = accumarray(1+gap(:),pairs(:),[pitch 1]);
% Differences of one pixel can be due to rasterization alone.
votes([1 2 end]) = 0;
% Two observed phases are ambiguous with the two ends of one cut.
% Always leave an aligned grid in contention when it fits that evidence.
aligned = numel(present)==2;
votes = votes(1:1+floor(pitch/2));
% Each end of the sheet can contribute one fewer sample of any
% repeating pattern than the other. Keep peaks within that variation.
freq = sqrt(max(votes));
if freq==0
    phases = {[]};
    return
end
peak = find(sqrt(votes)>=max(freq/2,freq-2) & ...
    votes>[0;votes(1:end-1)] & votes>=[votes(2:end);0]);
phases = cell(1,aligned+numel(peak));
for j=1:numel(peak)
    k = peak(j);
    near = max(3,k-1):min(k+1,numel(votes));
    step = near(votes(near)>=votes(k)/3)-1;
    if k-1==pitch/2
        step = k-1;
    end
    phases{aligned+j} = unique([step pitch-step]);
end
end

function [mate,loss] = pairSides(sides,owner,variation)
% Keep only the best two transitions per side. Blocking by edge limits
% the temporary correlation matrix to about four MiB at any page size.
n = numel(owner);
block = max(1,floor(2^20/n));
back = flipud(sides);
index = zeros(1,n);
score = zeros(2,n);
for first=1:block:n
    ids = first:min(n,first+block-1);
    fit = sides.'*back(:,ids);
    fit(owner.'==owner(ids)) = -1;
    [value,order] = maxk(fit,2,1);
    index(ids) = order(1,:);
    score(:,ids) = value;
end
% A single dark mark can match many of the short ends by chance.
% Count full contrast transitions, averaging across both observations.
% Scale the separation by the square root of the available support.
support = sqrt(1+(variation+variation(index))/2);
% The cosine loss is half the squared distance between unit profiles.
% Allow a quarter of that unit norm for extrapolation error instead
% of dividing by nearly zero when a common stroke repeats.
tolerance = .5*(1/4)^2;
rival = max(0,max(score(2,:),score(2,index)));
advantage = (min(score(1,:),score(1,index))-rival)./(1-rival+tolerance);
loss = 1./max(eps,support.*advantage);
mate = index;
mate(index(index)~=(1:n) | loss>=1) = 0;
end
