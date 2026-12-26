function layout = searchFrame(distance, rim, grid, width, required, squareFaces)
if nargin<6
    squareFaces = false;
end
% Each beam row is a partial permutation of pieces with four poses apiece.
% Traverse both frame orientations from the top and bottom. Mirroring the
% traversal preserves the grid adjacency used by the constraint check.
if nargin < 5
    required = [];
end
pieceCount = prod(grid);
poses = (1:4*pieceCount)';
piece = ceil(poses/4);
edge = @(direction) poses + mod(poses-1+direction,4) - mod(poses-1,4);
% Subtract the mean of each endpoint's best contact so a universally
% difficult cut does not displace an otherwise consistent partial board.
% Square faces already account for competing contacts on both ends.
if ~squareFaces
    distance = distance - .5*(min(distance,[],2) + min(distance));
end
layout = [];
best = inf;
for direction = 1:4
    reverse = direction > 2;
    if squareFaces && mod(direction,2)==1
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
    states = zeros(1,pieceCount);
    used = false(1,pieceCount);
    for slot = 1:pieceCount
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
            previous = edge(2-2*reverse);
            costs = costs + distance(previous(states(:,slot-1)),edge(2*reverse));
        end
        if column > 1
            left = edge(1);
            costs = costs + distance(left(states(:,slot-grid(1))),edge(3));
        end
        costs(used(:,piece)) = inf;
        if ~isempty(required)
            costs = reserveNeighbors(costs,states,used,piece,required,grid,slot,row,column);
        end
        rank = costs;
        if squareFaces && row<grid(1) && column>1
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
    end
    if ~isempty(cost) && cost(1) < best
        layout = reshape(states(1,:),grid);
        if reverse
            layout = flipud(layout);
        end
        best = cost(1);
    end
    grid = fliplr(grid);
end
end

function costs = reserveNeighbors(costs,states,used,piece,required,grid,slot,row,column)
% The only later neighbors in column-major order are below and to the
% right. Force the partner at the last opportunity before pruning the beam.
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
        last = at + (y < grid(1));
        last(x < grid(2)) = at(x < grid(2)) + grid(1);
        rows = find(waiting);
        costs(rows(~adjacent),piece==partner) = inf;
        costs(rows(last==slot),piece~=partner) = inf;
    end
end
end
