function layout = refitLines(layout,cost,rim)
% Reorder one whole row or column given the rest of a proposed frame.
% A cyclic displacement of a run cannot in general be undone by a
% sequence of improving swaps. The two fixed flanks turn this subproblem
% into a path with position costs and one-use piece identities.
sides = numel(rim);
gap = sides+1;
border = sides+2;
cost(border,border) = 0;
cost(1:sides,border) = rim;
cost(border,1:sides) = rim.';
turn = (1:sides).';
edges = turn-mod(turn-1,4)+mod(turn-1+(0:3),4);
edges(gap,:) = gap;
for axis=1:2
    [rows,cols] = size(layout);
    layout(layout==0) = gap;
    for row=1:rows
        line = layout(row,:);
        top = repmat(border,1,cols);
        bottom = top;
        if row>1
            top = edges(layout(row-1,:),3).';
        end
        if row<rows
            bottom = layout(row+1,:);
        end
        % Four alternative poses per piece, one common vacancy state.
        pieces = line(line~=gap);
        missing = cols-numel(pieces);
        choices = repmat(gap,4*numel(pieces)+(missing>0),1);
        choices(1:4*numel(pieces)) = reshape(edges(pieces,:).',[],1);
        face = edges(choices,:);
        slot = cost(face(:,1),top)+cost(face(:,3),bottom);
        slot(:,1) = slot(:,1)+cost(face(:,4),border);
        slot(:,end) = slot(:,end)+cost(face(:,2),border);
        links = cost(face(:,2),face(:,4));
        current = cumsum(4*(line~=gap))-3;
        current(line==gap) = numel(choices);
        value = sum(slot(current+(0:cols-1)*numel(choices)));
        value = value+sum(links(current(1:end-1)+(current(2:end)-1)*numel(choices)));
        order = shortestLine(slot,links,value,missing);
        if ~isempty(order)
            layout(row,:) = choices(order);
        end
    end
    layout(layout==gap) = 0;
    layout = jigsaw_auto.assembly.turnBoard(layout,3-2*axis);
end
end

function order = shortestLine(slot,links,incumbent,missing)
% Allowing reuse gives a lower bound on every suffix. Discard any
% partial permutation which cannot strictly improve the current path.
order = [];
[count,len] = size(slot);
bound = slot;
for k=len-1:-1:1
    bound(:,k) = slot(:,k)+min(links+bound(:,k+1).',[],2);
end
% Retain two prefixes per possible last pose on average.
width = 2*count;
cost = zeros(count,1);
paths = zeros(1,len);
used = false(count,1);
identity = ceil((1:count).'/4);
for k=1:len
    estimate = cost+bound(:,k);
    estimate(used(identity,:)) = inf;
    [value,index] = mink(estimate(:),min(width,numel(estimate)));
    keep = value<incumbent-1e-8;
    if ~any(keep)
        return
    end
    index = index(keep);
    [next,parent] = ind2sub(size(estimate),index);
    paths = paths(parent,:);
    paths(:,k) = next;
    used = used(:,parent);
    used(identity(next)+(0:numel(next)-1).'*count) = true;
    if missing>1
        used(identity(end),:) = sum(paths==count,2).'==missing;
    end
    cost = links(next,:).'+reshape(cost(index)+slot(next,k),1,[]);
end
order = paths(1,:);
end
