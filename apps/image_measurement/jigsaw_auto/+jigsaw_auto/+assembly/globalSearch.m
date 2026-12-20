function [best,bestCost] = globalSearch(layout,contacts,rim,seed,iterations,progress,region,advance,watch)
% Anneal complete boards under one objective. Restart from the best board
% so accepting a temporary uphill step cannot lose a previous solution.
[rows,columns] = size(layout);
positions = numel(layout);
poses = numel(rim);
relativeWeight = .5;
[seams,border] = jigsaw_auto.assembly.layoutModel(layout,contacts,rim,relativeWeight);
% Directed proposals sample only the first ten poses. A finite barrier
% keeps energy differences defined when the starting board has a bad join.
forbiddenCost = 1e4;
neighborCount = min(10,poses);
neighbors = cell(4,1);
for direction = 1:4
    seams{direction}(~isfinite(seams{direction})) = forbiddenCost;
    [~,neighbors{direction}] = mink(seams{direction},neighborCount,2);
end
stream = RandStream('mt19937ar','Seed',seed);
best = layout;
bestCost = score(best);
% Region factors require a new four-piece evaluation at each step.
period = 12000;
if ~isempty(region)
    period = 1500;
end
staleLimit = 3;
improvementTolerance = 1e-7;
stale = 0;
previous = inf;
% Empirical proposal shares in percent. Preserve draw order for replay.
moveLimits = cumsum([28 24 27 13 8]);
stepY = [-1 0 1 0];
stepX = [0 1 0 -1];
for iteration = 0:iterations-1
    phase = mod(iteration,period);
    if phase == 0
        if bestCost < previous-improvementTolerance
            stale = 0;
        else
            stale = stale+1;
        end
        if stale >= staleLimit
            break
        end
        if ~isempty(watch)
            watch(best);
        end
        previous = bestCost;
        if ~isempty(advance)
            advance(iteration/iterations);
        end
        current = best;
        currentCost = bestCost;
        if mod(iteration,10*period) == 0
            progress(sprintf('Search seed %d | cycle %d | objective %.3f', ...
                seed,1+iteration/period,bestCost));
        end
    end
    trial = current;
    move = randi(stream,100);
    first = randi(stream,positions);
    second = randi(stream,positions);
    [y,x] = ind2sub([rows columns],first);
    [otherY,otherX] = ind2sub([rows columns],second);
    if move <= moveLimits(1)
        % Place a promising neighbor, returning the displaced piece to its slot.
        side = randi(stream,4);
        ny = y+stepY(side);
        nx = x+stepX(side);
        if ny<1 || ny>rows || nx<1 || nx>columns
            continue
        end
        destination = sub2ind([rows columns],ny,nx);
        pose = neighbors{side}(current(first),randi(stream,neighborCount));
        origin = find(ceil(current/4)==ceil(pose/4),1);
        if isempty(origin) || origin==first
            continue
        end
        trial(destination) = pose;
        if origin ~= destination
            trial(origin) = 4*floor((current(destination)-1)/4)+randi(stream,4);
        end
    elseif move <= moveLimits(2)
        trial(first) = 4*floor((current(second)-1)/4)+randi(stream,4);
        if first ~= second
            trial(second) = 4*floor((current(first)-1)/4)+randi(stream,4);
        end
    elseif move <= moveLimits(3)
        % Swap disjoint blocks. Half turns preserve nonsquare footprints.
        h = randi(stream,min(3,rows));
        w = randi(stream,min(4,columns));
        disjoint = abs(y-otherY)>=h || abs(x-otherX)>=w;
        if max(y,otherY)+h-1>rows || max(x,otherX)+w-1>columns || ~disjoint
            continue
        end
        turns = 2*(randi(stream,2)-1);
        block = current(y:y+h-1,x:x+w-1);
        other = current(otherY:otherY+h-1,otherX:otherX+w-1);
        trial(y:y+h-1,x:x+w-1) = jigsaw_auto.assembly.turnBoard(other,turns);
        trial(otherY:otherY+h-1,otherX:otherX+w-1) = jigsaw_auto.assembly.turnBoard(block,turns);
    elseif move <= moveLimits(4)
        h = randi(stream,min(4,rows));
        w = randi(stream,min(4,columns));
        if y+h-1>rows || x+w-1>columns
            continue
        end
        block = current(y:y+h-1,x:x+w-1);
        trial(y:y+h-1,x:x+w-1) = jigsaw_auto.assembly.turnBoard(block,2);
    elseif randi(stream,2)==1
        y = randi(stream,rows);
        ends = sort(randi(stream,columns,[1 2]));
        strip = ends(1):ends(2);
        trial(y,strip) = circshift(current(y,strip),2*randi(stream,2)-3,2);
    else
        x = randi(stream,columns);
        ends = sort(randi(stream,rows,[1 2]));
        strip = ends(1):ends(2);
        trial(strip,x) = circshift(current(strip,x),2*randi(stream,2)-3,1);
    end
    trialCost = score(trial);
    % Cool in seam-cost units, retaining a small chance of crossing ties.
    temperature = .045 + (1-phase/period)^1.8;
    if trialCost < currentCost || rand(stream) < exp((currentCost-trialCost)/temperature)
        current = trial;
        currentCost = trialCost;
        if currentCost < bestCost
            bestCost = currentCost;
            best = current;
        end
    end
end
if isempty(region)
    [best,bestCost] = jigsaw_auto.assembly.blockRefine(best,contacts,rim,relativeWeight);
end

    function value = score(board)
        value = sum(border(sub2ind(size(border),(1:positions)',board(:))));
        left = board(:,1:end-1);
        right = board(:,2:end);
        value = value + sum(seams{2}(sub2ind([poses poses],left(:),right(:))));
        upper = board(1:end-1,:);
        lower = board(2:end,:);
        value = value + sum(seams{3}(sub2ind([poses poses],upper(:),lower(:))));
        if ~isempty(region)
            [fit,secondary] = jigsaw_auto.assembly.RegionLayout.factors(board,region.Z,region.T,region.ok);
            value = value + region.weight*sum(fit(:)) + .15*sum(secondary(:));
            if isfield(region,'model')
                prior = jigsaw_auto.matching.ArtworkPrior.cost(board,region.model);
                value = value + 2*sum(prior(:));
            end
        end
    end
end
