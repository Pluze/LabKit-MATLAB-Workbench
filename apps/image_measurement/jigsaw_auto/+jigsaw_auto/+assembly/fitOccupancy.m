function layout = fitOccupancy(cost,rim,grid,width,required)
% Search all compact frames up to a missing row, including exact
% rectangular factors out to a 3:1 aspect ratio. An explicit grid or a repair fixes the dimensions.
n = numel(rim)/4;
if isempty(grid)
    shapes = possibleFrames(n);
else
    shapes = sort(reshape(grid,[],2),2);
end
[guided,model] = jigsaw_auto.matching.squareWitness(cost,rim);
% Subtract an opportunity cost from every side. Each pose uses all four
% sides exactly once, so a finished board changes by a constant even
% when a side is on the border or faces a missing neighbor.
price = min(0,rim);
for pass=1:8
    offer = min(guided-price.',[],2);
    price = (price+min([zeros(size(price)) rim offer],[],2))/2;
end
reduced = guided-price-price.';
border = rim-price;
% Screen possible frames at common width. Counts that exactly fill a
% frame merit the full budget: an early mistake in a long column can
% otherwise make a second rectangular factor look much more likely.
probe = min(width,max(64,ceil(width/sqrt(n))));
width = min(width,ceil(40000/n));
closed = jigsaw_auto.assembly.nextContact(reduced,border,-price);
empty = [-price;0;0;0];
partial = min(closed,empty+empty.');
estimate = struct('bound',closed,'diagonal',false,'exposed',-price);
layout = [];
best = inf;
scores = inf(size(shapes,1),1);
for k=1:size(shapes,1)
    estimate.bound = partial;
    budget = probe;
    if prod(shapes(k,:))==n
        estimate.bound = closed;
        budget = width;
    end
    trial = jigsaw_auto.assembly.searchFrame(reduced,border,shapes(k,:),budget,required,true,estimate);
    [trial,scores(k)] = evaluate(trial,cost,rim,model,required);
    if scores(k)<best
        layout = trial;
        best = scores(k);
    end
end
% Keep a runner-up frame. A weak early seam in the winning geometry
% can leave the first pass with a spurious strip of empty cells.
[~,order] = mink(scores,min(2,numel(scores)));
for k=reshape(order,1,[])
    candidate = jigsaw_auto.assembly.searchFrame(cost,rim,shapes(k,:),width,required,true);
    [candidate,score] = evaluate(candidate,cost,rim,model,required);
    if score<best
        best = score;
        layout = candidate;
    end
end
if ~isempty(layout)
    % A column may lose a valid prefix before it closes a single loop.
    % Price the entire exposed frontier on the most promising frame.
    estimate.diagonal = true;
    estimate.bound = closed;
    if numel(layout)>n
        estimate.bound = partial;
    end
    trial = jigsaw_auto.assembly.searchFrame(reduced,border,size(layout),width, ...
        required,true,estimate);
    [trial,score] = evaluate(trial,cost,rim,model,required);
    if score<best
        layout = trial;
    end
    if isempty(required)
        cost = contactPrice(layout,cost,model);
        proposal = jigsaw_auto.assembly.refitLines(layout,cost,rim);
        if jigsaw_auto.assembly.frameEnergy(proposal,cost,rim,model)< ...
                jigsaw_auto.assembly.frameEnergy(layout,cost,rim,model)
            layout = proposal;
        end
    end
end
end

function [layout,score] = evaluate(layout,cost,rim,model,required)
% Favor occupied over empty slots by nine to one before observing
% the contacts. Count a vacancy once regardless of how many cuts face it.
score = inf;
if ~isempty(layout)
    [cost,correction] = contactPrice(layout,cost,model);
    prior = log(9)*nnz(layout==0)-correction;
    score = jigsaw_auto.assembly.frameEnergy(layout,cost,rim,model)+prior;
    if isempty(required)
        proposal = jigsaw_auto.assembly.polishFrame(layout,cost,rim);
        refined = jigsaw_auto.assembly.frameEnergy(proposal,cost,rim,model)+prior;
        if refined<score
            layout = proposal;
            score = refined;
        end
    end
end
end

function [cost,correction] = contactPrice(layout,cost,model)
% A weak join competes with leaving both sides uncovered. Charge for
% choosing one proposal from the full neighborhood of possible mates.
% Center at the expected number of joins for a random placement of the
% missing pieces. Every location pair is occupied with probability
% n(n-1)/m(m-1). A complete frame needs no correction.
slots = numel(layout);
n = nnz(layout);
correction = 0;
if slots>n
    choices = jigsaw_auto.matching.mateCount(size(cost,1));
    price = model.temperature*log(choices);
    cost = cost+price;
    possible = 2*slots-sum(size(layout));
    correction = price*possible*n*(n-1)/(slots*(slots-1));
end
end

function shapes = possibleFrames(n)
limit = n+ceil(sqrt(n));
% Try compact frames within the missing-piece budget. A complete
% rectangle can also explain a panorama up to three times as wide.
longest = floor(sqrt(limit));
[columns,rows] = ndgrid(2:3*longest,2:longest);
slots = rows.*columns;
compact = columns<=2*rows & slots>=n & slots<=limit;
complete = columns<=3*rows & slots==n;
keep = columns>=rows & (compact | complete);
shapes = [rows(keep) columns(keep)];
end
