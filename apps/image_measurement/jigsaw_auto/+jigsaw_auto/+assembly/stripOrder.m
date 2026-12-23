function links = stripOrder(samples,spacing,nearestSamples)
% Treat a strip and its half-turn as two states of the same piece.
% Solve for one predecessor and successor per piece with a dummy
% margin, then splice disjoint cycles into one open path.
n = numel(samples);
height = size(samples{1},1);
hasNearest = nargin==3;
rows = zeros(height,n);
strokes = zeros(height,n);
sides = zeros(height,2*n);
nearest = sides;
% In larger collections a single edge profile leaves more competing
% neighbors. Compare sampling depths for dense page orders while retaining
% the established narrow-edge score for smaller collections.
dense = n>=32;
narrow = sides;
average = sides;
width = zeros(1,n);
for k=1:n
    page = mean(samples{k},3);
    width(k) = size(page,2);
    % Normalize exposure by the light paper and stay one pixel off the
    % camera background. Preserve partially covered strokes.
    ink = 1-page/max(eps,max(page(:)));
    body = ink(:,2:end-1);
    rows(:,k) = mean(body,2);
    inset = min(2,floor((size(page,2)-2)/2));
    strokes(:,k) = mean(abs(diff(ink(:,inset+1:end-inset),1,2)),2);
    % A single dark edge pixel can be mat or paper shadow. The lightest
    % nearby column preserves gaps between printed words and numbers.
    depth = min(3,size(body,2));
    sides(:,k) = min(body(:,end-depth+1:end),[],2);
    sides(:,k+n) = flipud(min(body(:,1:depth),[],2));
    if hasNearest
        page = mean(nearestSamples{k},3);
        ink = 1-page/max(eps,max(page(:)));
        observed = ink(:,2:end-1);
        nearest(:,k) = min(observed(:,end-depth+1:end),[],2);
        nearest(:,k+n) = flipud(min(observed(:,1:depth),[],2));
    end
    if dense
        if hasNearest
            body = 1-mean(samples{k}(:,2:end-1,:),3)/max(eps,max(samples{k}(:)));
        end
        short = min(2,depth);
        narrow(:,k) = min(body(:,end-short+1:end),[],2);
        narrow(:,k+n) = flipud(min(body(:,1:short),[],2));
        average(:,k) = mean(body(:,end-depth+1:end),2);
        average(:,k+n) = flipud(mean(body(:,1:depth),2));
    end
end
% Infer a common reading direction up to a global half-turn from
% the antisymmetric part of the row projection.
delta = [asymmetry(rows);asymmetry(strokes)];
[~,seed] = max(sum(abs(delta'*delta),1));
profile = delta(:,seed);
for k=1:5
    reversed = profile'*delta<0;
    profile = sum(delta.*(1-2*reversed),2);
end
flip = [n+1:2*n 1:n];

% Compare independently sampled edge profiles. A true continuation
% should survive a small change in the sampling depth.
state = (1:n)+n*reversed;
[cost,margin] = edgeCost(sides,state,flip);
if isempty(cost)
    links = zeros(0,7);
    return
end
profileCount = 1;
if dense
    [second,other] = edgeCost(narrow,state,flip);
    [third,last] = edgeCost(average,state,flip);
    if ~isempty(second) && ~isempty(third)
        cost = (cost+second+third)/3;
        margin = (margin+other+last)/3;
        profileCount = 3;
    end
end
% Use the same page orientation for both forms of sampling. Each edge
% profile contributes one vote, irrespective of the number of samples.
if hasNearest
    [nearCost,nearMargin] = edgeCost(nearest,state,flip);
    if ~isempty(nearCost)
        cost = (profileCount*cost+nearCost)/(profileCount+1);
        margin = (profileCount*margin+nearMargin)/(profileCount+1);
    end
end
% A mismatch of line direction costs at most one full correlation
% range. Blank strips carry no directional evidence.
confidence = abs(profile'*delta)./max(eps,norm(profile)*sqrt(sum(delta.^2,1)));
penalty = 2*min(confidence.',confidence);
cost(state,flip(state)) = cost(state,flip(state))+penalty;
cost(flip(state),state) = cost(flip(state),state)+penalty;
order = state(successors(cost(state,state),margin(state),margin(flip(state))));
% The common line profile supplies a prior, but a strip with unclear
% direction may be better explained by both of its neighbors.
for attempt=1:3
    [candidate,best] = orientPath(order,cost,margin,flip);
    current = pathCost(order,cost,margin,flip);
    if best>=current-1e-12
        break
    end
    order = candidate;
    reordered = order(successors(cost(order,order),margin(order),margin(flip(order))));
    if pathCost(reordered,cost,margin,flip)<best
        order = reordered;
    end
end
% Retain every alternative for subsequent locked and excluded joins.
links = zeros(2*n*(n-1),7);
priority = false(size(links,1),1);
used = 0;
for i=1:n
    for j=i+1:n
        for a=[i i+n]
            for b=[j j+n]
                spin = 1-2*xor(a>n,b>n);
                x = (1+width(i))/2;
                y = (1+width(j))/2;
                move = x+(1-2*(a>n))*(spacing(i)+spacing(j))/2-spin*y;
                used = used+1;
                links(used,:) = [i j cost(a,b) spin 0 move (1-spin)*(height+1)/2];
                priority(used) = any(order(1:end-1)==a & order(2:end)==b) || ...
                    any(order(1:end-1)==flip(b) & order(2:end)==flip(a));
            end
        end
    end
end
links = [sortrows(links(priority,:),3);sortrows(links(~priority,:),3)];
end

function [cost,margin] = edgeCost(sides,state,flip)
% Subtract repeated line structure and normalize strength by the contrast
% before subtraction, keeping blank page margins distinguishable.
sides = movmean(sides,3,1);
contrast = sqrt(mean((sides-mean(sides,1)).^2,1));
cost = [];
margin = [];
if max(contrast)<eps
    return
end
margin = min(1,contrast/max(eps,median(contrast)));
background = mean([sides(:,state) flipud(sides(:,flip(state)))],2);
sides(:,state) = sides(:,state)-background;
sides(:,flip(state)) = sides(:,flip(state))-flipud(background);
sides = sides-mean(sides,1);
sides = margin.*sides./max(eps,sqrt(sum(sides.^2,1)));
cost = 1-sides'*flipud(sides(:,flip));
end

function [order,value] = orientPath(order,cost,margin,flip)
% Dynamic programming on the two possible orientations of each strip.
states = [order;flip(order)];
n = numel(order);
value = reshape(margin(flip(states(:,1))),2,1);
from = zeros(2,n);
for k=2:n
    [next,index] = min(value+cost(states(:,k-1),states(:,k)),[],1);
    value = next.';
    from(:,k) = index.';
end
[value,state] = min(value+reshape(margin(states(:,end)),2,1));
for k=n:-1:1
    order(k) = states(state,k);
    if k>1
        state = from(state,k);
    end
end
end

function value = pathCost(order,cost,margin,flip)
n = size(cost,1);
ids = order(1:end-1)+n*(order(2:end)-1);
value = sum(cost(ids))+margin(flip(order(1)))+margin(order(end));
end

function delta = asymmetry(rows)
delta = rows-flipud(rows);
delta = delta./max(eps,sqrt(sum(delta.^2,1)));
end

function path = successors(cost,right,left)
% Put the dummy after the right page edge and before the left one.
n = size(cost,1);
cost = [cost right.';left 0];
cost(1:n+2:end) = inf;
pairs = jigsaw_auto.assembly.assignRows(cost);
next = zeros(1,n+1);
next(pairs(:,1)) = pairs(:,2);
% Exchange outgoing edges across different components at minimum loss.
for step=1:n
    group = 1:n+1;
    for k=1:n+1
        group(group==group(k)) = group(next(k));
    end
    if all(group==group(1))
        break
    end
    choices = cost(:,next);
    loss = choices-diag(choices);
    loss = loss+loss.';
    loss(group==group.') = inf;
    [~,slot] = min(loss(:));
    [i,j] = ind2sub(size(loss),slot);
    next([i j]) = next([j i]);
end
path = zeros(1,n);
cursor = n+1;
for k=1:n
    cursor = next(cursor);
    path(k) = cursor;
end
end
