function path = pictureStrips(samples,spacing,trace)
% Pair oriented cuts by texture variations rather than overall exposure.
n = numel(samples);
height = size(samples{1},1);
width = zeros(1,n);
outer = zeros(2*n,height,3);
inner = outer;
for k=1:n
    tile = samples{k};
    width(k) = size(tile,2);
    % Symmetric sampling in the cut's own direction. The first
    % sensor column mixes the print with the support underneath.
    columns = min(width(k),[2 3 4 6]);
    outer(k,:,:) = permute(mean(tile(:,end+1-columns(1:2),:),2),[2 1 3]);
    outer(k+n,:,:) = permute(mean(tile(end:-1:1,columns(1:2),:),2),[2 1 3]);
    inner(k,:,:) = permute(mean(tile(:,end+1-columns(3:4),:),2),[2 1 3]);
    inner(k+n,:,:) = permute(mean(tile(end:-1:1,columns(3:4),:),2),[2 1 3]);
end
% Transport along a line of constant intensity. The outer samples
% lie two pixels from the cut, 2.5 pixels closer than the inner pair.
line = movmean(outer,3,2);
normal = line-movmean(inner,3,2);
along = (line(:,[2:end end],:)-line(:,[1 1:end-1],:))/2;
cross = movmean(mean(normal.*along,3),11,2);
power = movmean(mean(along.^2,3),11,2);
drift = (2/2.5)*cross./(power+.01^2);
edge = jigsaw_auto.assembly.transportBand(outer,min(2,max(-2,drift)));
flip = [n+1:2*n 1:n];
% Match narrow strokes and longer runs of texture. Use equal support
% for absolute contrast and for locally normalized strokes in shadow.
fine = response(edge,flip,3,min(height,25));
coarse = response(edge,flip,min(height,9),min(height,75));
% A smooth, straight edge contributes little information about
% adjacency. Discount profile variations below a fifth of a pixel.
profile = trace./sqrt(mean(trace.^2,2)+.2^2);
match = profile*profile(flip,end:-1:1).'/size(profile,2);
texture = (fine+coarse)/2;
weight = profileWeight(texture(:,flip),-match(:,flip));
cost = 1-(2*texture-weight*match)/(2+weight);
state = directions(cost,flip,n);
path = struct('width',width,'height',height,'spacing',spacing, ...
    'state',state,'cost',cost,'margin',ones(1,2*n),'source',"Picture edges", ...
    'blank',false(1,n),'paper',false);
end

function weight = profileWeight(texture,shape)
% Estimate the usefulness of the contour independently of its proposed
% neighbors. A straight blade produces mostly sensor noise. Its trace
% does not repeat on the opposite side of a strong texture match.
n = size(texture,1)/2;
row = (1:2*n).';
owner = mod(row-1,n);
other = owner~=owner.';
texture(~other) = -inf;
[~,mate] = max(texture,[],2);
a = row(mate(mate)==row & mate>row);
weight = 0;
if numel(a)<2
    return
end
background = shape(other);
evidence = shape(a+2*n*(mate(a)-1));
% Subtract one standard error, then saturate at one random-pair
% deviation. A contour cannot have more weight than a texture band.
signal = mean(evidence)-mean(background)-std(evidence)/sqrt(numel(a));
weight = max(0,min(1,signal/max(eps,std(background))));
end

function gain = response(edge,flip,small,large)
x = movmean(edge,small,2)-movmean(edge,large,2);
% Do not amplify variations below about five levels of an 8-bit sensor.
scale = sqrt(movmean(mean(x.^2,3),large,2)+(5/255)^2);
gain = (correlation(x,flip)+correlation(x./scale,flip))/2;
end

function gain = correlation(x,flip)
x = x-mean(x,2);
noise = 3/255;
x = x./sqrt(mean(mean(x.^2,3),2)+noise^2);
a = reshape(x,numel(flip),[]);
b = reshape(x(flip,end:-1:1,:),numel(flip),[]);
gain = a*b.'/size(a,2);
end

function state = directions(cost,flip,n)
% Orient connected runs along their strongest available contacts.
% Each end can be used once. Join independent runs only, considering
% the margin to the second best at both endpoints.
d = cost(:,flip);
owner = [1:n 1:n];
d(owner.'==owner) = inf;
ranked = sort(d,2);
second = ranked(:,2);
margin = d-(second+second.')/2;
[~,keys] = sort(margin(:));
group = 1:n;
used = false(1,2*n);
reversed = false(1,n);
for k=1:numel(keys)
    a = mod(keys(k)-1,2*n)+1;
    b = ceil(keys(k)/(2*n));
    i = owner(a);
    j = owner(b);
    if used(a) || used(b) || group(i)==group(j)
        continue
    end
    join = group==group(j);
    if xor(reversed(i),a>n)==xor(reversed(j),b>n)
        reversed(join) = ~reversed(join);
    end
    group(join) = group(i);
    used([a b]) = true;
    if all(group==group(i))
        break
    end
end
state = (1:n)+n*reversed;
end
