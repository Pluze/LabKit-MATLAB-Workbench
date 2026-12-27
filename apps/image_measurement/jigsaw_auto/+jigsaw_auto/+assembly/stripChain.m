function [links,order] = stripChain(path,required,blocked)
% The open chain uses one orientation of each physical strip. A manual
% join constrains identity without forcing a particular reading direction.
width = path.width;
height = path.height;
spacing = path.spacing;
n = numel(width);
flip = [n+1:2*n 1:n];
state = path.state;
cost = path.cost;
margin = path.margin;
% One missing lock must cost more than replacing the whole open path.
if ~isempty(required) || ~isempty(blocked)
    values = [cost(:);margin(:)];
    budget = (n+1)*(max(values)-min(values)+1);
    for k=1:size(required,1)
        i = required(k,1)+[0 n];
        j = required(k,2)+[0 n];
        cost(i,j) = cost(i,j)-budget;
        cost(j,i) = cost(j,i)-budget;
    end
    for k=1:size(blocked,1)
        i = blocked(k,1)+[0 n];
        j = blocked(k,2)+[0 n];
        cost(i,j) = cost(i,j)+budget;
        cost(j,i) = cost(j,i)+budget;
    end
end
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
order = moveRuns(order,cost,margin,flip);
% Retain every alternative for subsequent locked and excluded joins.
links = zeros(2*n*(n-1),7);
priority = false(size(links,1),1);
next = zeros(1,2*n);
next(order(1:end-1)) = order(2:end);
next(flip(order(2:end))) = flip(order(1:end-1));
used = 0;
for i=1:n
    for j=i+1:n
        for a=[i i+n]
            for b=[j j+n]
                spin = 1-2*xor(a>n,b>n);
                x = (1+width(i))/2;
                y = (1+width(j))/2;
                move = x+(1-2*(a>n))*(spacing(i)+spacing(j))/2-spin*y;
                shift = complex(move,(1-spin)*(height+1)/2);
                if isfield(path,'axis')
                    % Return contact poses in the original rectified
                    % tiles, the same coordinates used for grading.
                    distance = (1-2*(a>n))*(spacing(i)+spacing(j))/2;
                    spin = spin*path.axis(i)/path.axis(j);
                    shift = path.center(i)+path.axis(i)*distance-spin*path.center(j);
                end
                used = used+1;
                links(used,:) = [i j path.cost(a,b) real(spin) imag(spin) real(shift) imag(shift)];
                priority(used) = next(a)==b;
            end
        end
    end
end
chosen = links(priority,1:2);
if ~all(ismember(required,chosen,'rows')) || any(ismember(blocked,chosen,'rows'))
    error("jigsaw_auto:NoFit","Could not place these joins on one strip chain. Undo a lock or choose another pair.");
end
links = [sortrows(links(priority,:),3);sortrows(links(~priority,:),3)];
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

function order = moveRuns(order,cost,margin,flip)
% Turning an entire run end for end preserves all its internal joins.
% Only the two cuts change. Treat either page margin as a cut too.
n = numel(order);
dummy = 2*n+1;
cost = [cost margin.';margin(flip) 0];
flip = [flip dummy];
cuts = 1:n+1;
for pass=1:n
    left = [dummy order];
    right = [order dummy];
    before = cost(left+dummy*(right-1));
    % Charge half of the old seam at each loose end. Every changed
    % edge then has a comparable cost for either direction of a run.
    old = (before.'+before)/2;
    ends = cost(left,flip(left))-old;
    starts = cost(flip(right),right)-old;
    loss = ends+starts;
    loss(cuts.'>=cuts) = inf;
    [best,index] = min(loss(:));
    if best < -1e-12
        [first,last] = ind2sub(size(loss),index);
        order(first:last-1) = flip(order(last-1:-1:first));
        continue
    end
    % The four remaining 3-opt exchanges all replace three seams.
    % Exchange the runs, reverse both in place or exchange while
    % reversing the first or second run. Internal joins are unchanged.
    across = cost(left,right)-old;
    for middle=2:n
        head = 1:middle-1;
        tail = middle+1:n+1;
        bridge = across(tail,head).';
        loss = [across(head,middle)+across(middle,tail)+bridge;
            ends(head,middle)+starts(middle,tail)+bridge;
            across(head,middle)+ends(middle,tail)+starts(head,tail);
            starts(head,middle)+across(middle,tail)+ends(head,tail)];
        [candidate,index] = min(loss(:));
        if candidate<best
            best = candidate;
            [first,move,offset] = ind2sub([numel(head) 4 numel(tail)],index);
            cut = middle;
            last = middle+offset;
        end
    end
    if best>=-1e-12
        break
    end
    a = order(first:cut-1);
    b = order(cut:last-1);
    if move==2 || move==3
        a = flip(a(end:-1:1));
    end
    if move==2 || move==4
        b = flip(b(end:-1:1));
    end
    if move==2
        order(first:last-1) = [a b];
    else
        order(first:last-1) = [b a];
    end
end
end
