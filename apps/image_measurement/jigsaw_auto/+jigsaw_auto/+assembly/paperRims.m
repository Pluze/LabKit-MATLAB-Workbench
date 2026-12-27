function links = paperRims(masks)
% Index tooth patterns on the four outward silhouettes of ragged cuts.
% A half-turn reverses both the normal and the walk along the seam.
% An opposing trace therefore has the same differences in reverse order.
n = numel(masks);
width = reshape(cellfun(@(m) size(m,2),masks),[],1);
height = reshape(cellfun(@(m) size(m,1),masks),[],1);
base = [ones(n,1)+1i;width+1i;complex(width,height);1+1i*height];
normal = repelem([1;1i;-1;-1i],n);
count = [height;width;height;width];
offset = cumsum(count)-count;
side = repelem((1:4*n).',count);
trace = nan(numel(side),1);
for k=1:n
    face = masks{k};
    for j=k:n:4*n
        [seen,last] = max(fliplr(face),[],2);
        trace(offset(j)+find(seen)) = size(face,2)-last(seen);
        face = rot90(face);
    end
end
% Short windows survive isolated losses. Longer ones disambiguate more
% slowly varying teeth. Vary the sampling distance across the same cut.
% A scanner may miss an isolated boundary pixel. Index the envelope
% across one-sample notches as well, but verify on the unaltered trace.
smooth = trace;
interior = find(side(1:end-2)==side(3:end))+1;
smooth(interior) = max(trace(interior),min(trace(interior-1),trace(interior+1)));
steps = [1 2 3 4 6 8];
poses = cell(6,numel(steps));
for k=1:numel(steps)
    poses{1,k} = propose(base,normal,offset,trace,side,7,steps(k));
    poses{2,k} = propose(base,normal,offset,trace,side,13,steps(k));
    if steps(k)<=4
        poses{3,k} = propose(base,normal,offset,trace,side,22,steps(k));
        poses{4,k} = propose(base,normal,offset,smooth,side,13,steps(k));
        poses{5,k} = propose(base,normal,offset,smooth,side,22,steps(k));
    end
    if steps(k)<=2
        poses{6,k} = propose(base,normal,offset,trace,side,52,steps(k));
    end
end
poses = unique(vertcat(poses{:}),'rows');
if isempty(poses)
    links = zeros(0,7);
    return
end
a = poses(:,1);
b = poses(:,2);
spin = -normal(a)./normal(b);
shift = complex(poses(:,3),poses(:,4));
% Discount local coincidences. Check every row of the common span for
% separation or penetration in the proposed first face's coordinates.
origin = (base(b).*spin+shift-base(a))./normal(a);
lo = max(0,imag(origin)-count(b)+1);
hi = min(count(a),imag(origin)+1);
len = hi-lo;
pair = reshape(repelem((1:numel(a)).',len),[],1);
row = (0:numel(pair)-1).'-reshape(repelem(cumsum(len)-len,len),[],1)+lo(pair);
first = trace(offset(a(pair))+row+1);
last = trace(offset(b(pair))+imag(origin(pair))-row+1);
gap = real(origin(pair))-1-first-last;
touch = gap==0;
hits = accumarray(pair,double(touch));
overlap = accumarray(pair,double(gap<0));
% Straight runs are common even on unrelated fragments. Count changes
% of depth only where both adjacent samples touch. A step of height h
% can distinguish at most h+1 offsets. Compare the combined evidence
% with the number of competing oriented faces (a screening heuristic).
bend = touch(1:end-1) & touch(2:end) & diff(pair)==0;
relief = log2(1+abs(diff(first)));
relief(~bend) = 0;
evidence = accumarray(pair,[0;relief]);
% Require a majority of contacts even with threshold damage to both
% outlines. No internal break permits one face to pierce the other.
i = mod(a-1,n)+1;
j = mod(b-1,n)+1;
% A mere corner touch should not vote for a loop. Require contact
% across at least half the narrower cut.
narrow = min(height,width);
% At least one real bend must survive. Sensor dropouts can make
% straight page borders look complementary in an index.
keep = overlap==0 & evidence>0 & 5*hits>=3*len & 2*hits>=min(narrow(i),narrow(j));
minimum = log2(4*n);
cost = (len-hits)./len+minimum./max(1,evidence);
links = [i j cost real(spin) imag(spin) poses(:,3:4)];
[~,order] = sort(cost(keep));
indices = find(keep);
indices = indices(order);
% Two faces naming one pose are one measurement. Without a second
% path require one extra bit (two-to-one margin) over the search space.
[~,first] = unique(links(indices,[1 2 4:7]),'rows','stable');
indices = indices(first);
links = links(indices,:);
closed = jigsaw_auto.assembly.paperLoops(links,complex(width,height));
% A seam supported on only part of its span is less reliable.
standalone = evidence(indices).*hits(indices)./len(indices)>=minimum+1;
links = links(closed | standalone,:);
end

function votes = propose(base,normal,offset,trace,side,span,step)
n = numel(base)/4;
reach = span*step;
start = find(side(1:end-reach)==side(1+reach:end));
forward = zeros(numel(start),1);
back = forward;
% Clip slopes beyond two pixels per sample so that a torn tooth cannot
% occupy more digits than a shallow one. Keep the actual coordinates.
% At most 22 base-five digits fit exactly in a double. For a longer
% trace index the locations of changes, then verify the measured depths.
radix = 5;
if span>22
    radix = 2;
end
for k=0:span-1
    pos = start+k*step;
    delta = trace(pos+step)-trace(pos);
    if radix==2
        digit = double(delta~=0);
    else
        digit = max(-2,min(2,delta))+2;
    end
    forward = radix*forward+digit;
    back = back+radix^k*digit;
end
% A missing silhouette sample must never become a landmark.
missing = [0;cumsum(~isfinite(trace))];
valid = find(forward~=back & missing(start+reach+1)==missing(start));
[key,order] = sort(min(forward(valid),back(valid)));
begins = [1;find(diff(key)~=0)+1;numel(key)+1];
% Exhaust the pairs in a small bucket, rejecting repeated flat patterns.
sizeOfBucket = diff(begins);
rare = reshape(repelem(sizeOfBucket<=4,sizeOfBucket),[],1);
slots = valid(order);
candidates = cell(1,3);
for delta=1:3
    index = find(rare(1:end-delta) & key(1:end-delta)==key(1+delta:end));
    candidates{delta} = [slots(index) slots(index+delta)];
end
pairs = vertcat(candidates{:});
first = pairs(:,1);
last = pairs(:,2);
keep = forward(first)==back(last);
i = start(first(keep))+floor(span/2)*step;
j = start(last(keep))+ceil(span/2)*step;
a = side(i);
b = side(j);
swap = mod(a-1,n)>mod(b-1,n);
same = mod(a-b,n)==0;
firstIndex = i;
i(swap) = j(swap);
j(swap) = firstIndex(swap);
a = side(i);
b = side(j);
% Coordinates of the midpoint samples in the two source images.
first = base(a)+normal(a).*complex(trace(i),i-offset(a)-1);
last = base(b)+normal(b).*complex(trace(j),j-offset(b)-1);
spin = -normal(a)./normal(b);
shift = first+normal(a)-spin.*last;
matched = [a b real(shift) imag(shift)];
votes = matched(~same,:);
end
