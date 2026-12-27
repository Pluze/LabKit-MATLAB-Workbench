function layout = searchFrame(distance,rim,grid,width,required,prepared,estimate)
if nargin<7
    estimate = [];
end
if nargin<6
    prepared = false;
end
% Each beam row is a partial permutation of pieces with four poses apiece.
% Traverse both frame orientations from the top and bottom. Mirroring the
% traversal preserves the grid adjacency used by the constraint check.
if nargin < 5
    required = [];
end
slots = prod(grid);
pieceCount = size(distance,1)/4;
vacancies = slots-pieceCount;
last = 4*pieceCount;
layout = [];
% Joint look-ahead needs a cubic table of three-pose tests. Once the
% number of poses exceeds the active beam, use side prices directly.
withFrontier = ~isempty(estimate);
predict = prepared && ~withFrontier && pieceCount<=80;
if vacancies<0
    return
end
% Subtract the mean of each endpoint's best contact so a universally
% difficult cut does not displace an otherwise consistent partial board.
% Calibrated evidence already includes the competing ends.
if ~prepared && vacancies==0
    distance = distance - .5*(min(distance,[],2) + min(distance));
end
% All empty slots are indistinguishable. Give them a single pose,
% consumed only when their common budget is exhausted. A side facing
% a gap is exposed, with no evidence of either a match or a rim.
if vacancies>0
    exposed = zeros(last,1);
    if withFrontier
        exposed = estimate.exposed;
    end
    distance = [distance exposed;exposed.' 0];
    rim = [rim;0];
end
poses = (1:size(distance,1))';
piece = ceil(poses/4);
edge = @(direction) min(last+1,poses + mod(poses-1+direction,4) - mod(poses-1,4));
best = inf;
for direction = 1:4
    reverse = direction > 2;
    if predict && mod(direction,2)==1
        % The next slot can close two seams. Minimize their joint
        % cost over a single shared pose before pruning its parents.
        down = distance(edge(2-2*reverse),edge(2*reverse));
        across = distance(edge(1),edge(3));
        bound = zeros(size(distance));
        for k=1:numel(poses)
            bound(:,k) = min(across+down(k,:),[],2);
        end
    end
    cost = 0;
    order = (1:slots).';
    if withFrontier
        if estimate.diagonal
            % Close short cycles before committing to a long column.
            [y,x] = ind2sub(grid,order);
            [~,order] = sortrows([x+y x]);
        end
        when = zeros(1,slots);
        when(order) = 1:slots;
        boundary = last+2;
        unseen = last+3;
        ahead = estimate.bound;
        if reverse
            ahead = ahead.';
        end
        cost = ahead(boundary,boundary)+(grid(1)-1)*ahead(unseen,boundary) ...
            +(grid(2)-1)*ahead(boundary,unseen);
    end
    states = zeros(1,slots);
    used = false(1,pieceCount+(vacancies>0));
    emptyCount = 0;
    down = edge(2-2*reverse);
    across = edge(1);
    for step = 1:slots
        slot = order(step);
        [row,column] = ind2sub(grid,slot);
        physicalRow = row;
        if reverse
            physicalRow = grid(1)+1-row;
        end
        border = [physicalRow==1 column==grid(2) physicalRow==grid(1) column==1];
        penalty = zeros(numel(poses),1);
        for side = find(border)
            penalty = penalty + rim(edge(side-1));
        end
        costs = cost + penalty';
        if row > 1
            costs = costs + distance(down(states(:,slot-1)),edge(2*reverse));
        end
        if column > 1
            costs = costs + distance(across(states(:,slot-grid(1))),edge(3));
        end
        if withFrontier
            % Replace the estimate on this cell by its measured contacts.
            % Only its two forward neighbors have changed information.
            above = boundary;
            west = boundary;
            if row>1
                above = down(states(:,slot-1));
            end
            if column>1
                west = across(states(:,slot-grid(1)));
            end
            here = above+(west-1)*size(ahead,1);
            costs = costs-reshape(ahead(here),[],1);
            if row<grid(1)
                other = unseen;
                if column==1
                    other = boundary;
                elseif when(slot-grid(1)+1)<step
                    other = across(states(:,slot-grid(1)+1));
                end
                costs = costs+(ahead(down,other)-ahead(unseen,other)).';
            end
            if column<grid(2)
                other = unseen;
                if row==1
                    other = boundary;
                elseif when(slot+grid(1)-1)<step
                    other = down(states(:,slot+grid(1)-1));
                end
                costs = costs+(ahead(other,across)-ahead(other,unseen));
            end
        end
        costs(used(:,piece)) = inf;
        if ~isempty(required)
            costs = reserveNeighbors(costs,states,used,piece,required,grid,step,row,column,order);
        end
        rank = costs;
        if predict && row<grid(1) && column>1
            rank = rank+bound(states(:,slot+1-grid(1)),:);
        end
        [~,indices] = mink(rank(:),min(width,nnz(isfinite(rank))));
        cost = reshape(costs(indices),[],1);
        if isempty(indices)
            break
        end
        [parent,pose] = ind2sub(size(costs),indices);
        states = states(parent,:);
        states(:,slot) = pose;
        used = used(parent,:);
        beamSize = numel(indices);
        used((1:beamSize)' + (piece(pose)-1)*beamSize) = true;
        if vacancies>0
            emptyCount = reshape(emptyCount(parent),[],1)+(pose>last);
            used(:,end) = emptyCount==vacancies;
        end
    end
    if ~isempty(cost) && cost(1) < best
        layout = reshape(states(1,:),grid);
        layout(layout>last) = 0;
        if reverse
            layout = flipud(layout);
        end
        best = cost(1);
    end
    grid = fliplr(grid);
end
end

function costs = reserveNeighbors(costs,states,used,piece,required,grid,step,row,column,order)
% Both traversals leave only the bottom and right neighbors unfilled.
% Force a locked partner at the last opportunity in the chosen order.
when = zeros(1,numel(order));
when(order) = 1:numel(order);
for pairIndex = 1:size(required,1)
    pair = required(pairIndex,:);
    for endpoint = 1:2
        anchor = pair(endpoint);
        partner = pair(3-endpoint);
        waiting = used(:,anchor) & ~used(:,partner);
        if ~any(waiting)
            continue
        end
        [~,at] = max(ceil(states(waiting,:)/4)==anchor,[],2);
        [y,x] = ind2sub(grid,at);
        adjacent = abs(y-row) + abs(x-column) == 1;
        below = at+(y<grid(1));
        right = at+grid(1)*(x<grid(2));
        last = max(when(below),when(right));
        rows = find(waiting);
        costs(rows(~adjacent),piece==partner) = inf;
        costs(rows(last==step),piece~=partner) = inf;
    end
end
end
