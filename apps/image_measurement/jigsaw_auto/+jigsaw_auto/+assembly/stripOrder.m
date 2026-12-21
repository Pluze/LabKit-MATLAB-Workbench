function links = stripOrder(samples,spacing)
% Treat a strip and its half-turn as two states of the same piece.
% Solve for one predecessor and successor per piece with a dummy
% margin, then splice disjoint cycles into one open path.
n = numel(samples);
height = size(samples{1},1);
rows = zeros(height,n);
strokes = zeros(height,n);
sides = zeros(height,2*n);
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

% Subtract the repeated line pattern before comparing individual strokes.
sides = movmean(sides,3,1);
state = (1:n)+n*reversed;
% A blank outside margin belongs at an end. Measure its contrast
% before subtracting line spacing, which would make two margins agree.
contrast = sqrt(mean((sides-mean(sides,1)).^2,1));
% A uniform sheet supplies no evidence for even a single join.
if max(contrast)<eps
    links = zeros(0,7);
    return
end
margin = min(1,contrast/max(eps,median(contrast)));
background = mean([sides(:,state) flipud(sides(:,flip(state)))],2);
sides(:,state) = sides(:,state)-background;
sides(:,flip(state)) = sides(:,flip(state))-flipud(background);
sides = sides-mean(sides,1);
sides = margin.*sides./max(eps,sqrt(sum(sides.^2,1)));
cost = 1-sides'*flipud(sides(:,flip));
% A mismatch of line direction costs at most one full correlation
% range. Blank strips carry no directional evidence.
confidence = abs(profile'*delta)./max(eps,norm(profile)*sqrt(sum(delta.^2,1)));
penalty = 2*min(confidence.',confidence);
cost(state,flip(state)) = cost(state,flip(state))+penalty;
cost(flip(state),state) = cost(flip(state),state)+penalty;
order = state(successors(cost(state,state),margin(state),margin(flip(state))));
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
