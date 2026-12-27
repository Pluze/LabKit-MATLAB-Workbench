function proposals = rimPaths(frame)
% Trace opposite sides of the same sheet. Each path runs clockwise
% with the exterior above it. Pair only complementary sets of pieces.
m = numel(frame.axis);
n = m/4;
piece = ceil((1:m)'/4);
first = frame.outer(:,1);
last = frame.outer(:,3);
% Subtract a per-piece lower estimate. Every completed layout uses each
% piece once, so this reordering affects pruning but not the final loss.
% Reserve two starts and ends, priced against the next competing corner.
enter = min(frame.cost,[],1).';
leave = min(frame.cost,[],2);
starts = mink(first-enter,3);
ends = mink(last-leave,3);
value = frame.outer(:,2)+.5*(min(enter,first-starts(3))+min(leave,last-ends(3)));
base = min(reshape(value,4,n),[],1).';
outer = frame.outer(:,2)-base(piece);
proposals = {};
if any(~isfinite(outer))
    return
end
% Keep a range of path lengths for staggered cuts and T junctions.
% Bound the queue independently of picture resolution.
width = 1200;
longest = min(n-2,ceil(n/2)+max(1,floor(sqrt(n)/2)));
shortest = n-longest;
groups = cell(longest,1);
path = (1:m).';
loss = first+outer;
used = logical(eye(n));
used = used(piece,:);
for count=2:longest
    total = loss+outer.'+frame.cost(path(:,end),:);
    total(used(:,piece)) = inf;
    if count>=shortest
        [group.pose,group.cost] = extend(path,total+last.',width);
        group.subset = sum(2.^(ceil(group.pose/4)-1),2);
        groups{count} = group;
    end
    [path,loss,parent,added] = extend(path,total,width);
    if isempty(path)
        break
    end
    used = used(parent,:);
    used((1:numel(added))'+numel(added)*(piece(added)-1)) = true;
end
byLength = cell(1,floor(n/2));
for count=shortest:floor(n/2)
    top = groups{count};
    bottom = groups{n-count};
    if isempty(top) || isempty(bottom)
        continue
    end
    [i,j] = find(top.subset+bottom.subset.'==2^n-1);
    if count*2==n
        % Swapping these two paths just turns the sheet upside down.
        different = i<j;
        i = i(different);
        j = j(different);
    end
    if isempty(i)
        continue
    end
    loss = top.cost(i)+bottom.cost(j);
    [loss,index] = mink(loss,min(768,numel(loss)));
    byLength{count} = comparePaths(frame,top.pose(i(index),:),bottom.pose(j(index),:),loss);
end
proposals = [byLength{:}];
if ~isempty(proposals)
    % Refine several complete, mutually exclusive layouts.
    score = cellfun(@(p) p.cost,proposals);
    [~,order] = mink(score,min(5,numel(score)));
    proposals = proposals(order);
end
end

function [next,cost,parent,pose] = extend(path,total,width)
[cost,indices] = mink(total(:),min(width,nnz(isfinite(total))));
[parent,pose] = ind2sub(size(total),indices);
next = [path(parent,:) pose];
end

function proposals = comparePaths(frame,top,bottom,loss)
% The two internal envelopes should sum to one height over the entire
% span, even when a single long cut borders several shorter ones.
n = size(top,2)+size(bottom,2);
[x,upper] = locations(frame,top);
[y,lower] = locations(frame,bottom);
width = (upper+lower)/2;
sample = ((1:8*n)-.5)/(8*n);
[a,colorA] = profile(frame,top,x,width.*sample);
[b,colorB] = profile(frame,bottom,y,width.*(1-sample));
height = median(a+b,2);
shape = log(1+((a+b-height)/2.5).^2);
color = log(1+mean((colorA-colorB).^2,3)/.08^2);
closure = log(1+((upper-lower)/3).^2);
score = loss+.9*n/2*mean(shape+.9*color,2)+closure;
score(min(upper,lower)<=0 | height<=0) = inf;
[~,order] = mink(score,min(5,nnz(isfinite(score))));
proposals = cell(1,numel(order));
for k=1:numel(order)
    j = order(k);
    path = [top(j,:) bottom(j,:)].';
    target = [x(j,:)*width(j)/upper(j) ...
        width(j)*(1-y(j,:)/lower(j))+1i*height(j)].';
    direction = [ones(size(top,2),1);-ones(size(bottom,2),1)];
    spin = direction./frame.axis(path);
    shift = target-spin.*frame.origin(path);
    [~,owner] = sort(path);
    proposals{k} = struct('spin',spin(owner),'shift',shift(owner), ...
        'width',width(j),'height',height(j),'cost',score(j));
end
end

function [x,width] = locations(frame,path)
id = path(:,1:end-1)+numel(frame.axis)*(path(:,2:end)-1);
distance = reshape(frame.shift(id),size(id));
x = -frame.bounds(path(:,1),1)+[zeros(size(path,1),1) cumsum(distance,2)];
width = x(:,end)+frame.bounds(path(:,end),2);
end

function [height,rgb] = profile(frame,path,x,position)
height = zeros(size(position));
owner = ones(size(position));
step = frame.across(2)-frame.across(1);
for k=1:size(path,2)
    column = 1+round((position-x(:,k)-frame.across(1))/step);
    column = max(1,min(numel(frame.across),column));
    index = path(:,k)+numel(frame.axis)*(column-1);
    depth = reshape(frame.height(index),size(position));
    hit = depth>height;
    height(hit) = depth(hit);
    owner(hit) = index(hit);
end
table = reshape(frame.color,[],3);
rgb = reshape(table(owner(:),:),[size(position) 3]);
end
