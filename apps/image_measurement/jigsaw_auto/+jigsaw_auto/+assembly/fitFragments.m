function [spin,shift,groups,edges,residual] = fitFragments(links,required,blocked,inside,masks,centers)
% Each row maps the right fragment to the left with a complex similarity.
% Fit a forest, then allow extra contacts only when their poses close a loop.
n = numel(inside);
radius = sqrt(cellfun(@numel,inside))/2;
% Exact quarter-turn matches on a shared pixel lattice have no sampling
% drift. Do not average neighboring translations into a fractional pose.
lattice = ~isempty(links) && all(all(links(:,4:7)==round(links(:,4:7)))) && ...
    all(sum(links(:,4:5).^2,2)==1);
% A filled rectangle on the lattice stays axis aligned. Its intersection
% area counts exactly the same pixels as a mask lookup. Edited exclusions
% still require the expanded forbidden footprint.
extent = [];
if lattice && isempty(blocked) && all(cellfun(@numel,inside)==reshape(cellfun(@numel,masks),1,[]))
    extent = zeros(1,n);
    for k=1:n
        extent(k) = complex(size(masks{k},2),size(masks{k},1));
    end
end
forced = ismember(links(:,1:2),required,'rows');
allowed = ~ismember(links(:,1:2),blocked,'rows');
order = [find(forced);find(allowed & ~forced)];
% For dense continuous searches, seed growth with independently closed
% triangles. Never alter the measured costs or vote through an excluded cut.
% Four relative edge choices already describe every half-turn of two
% strips. Only the denser sliding-window search has competing landmarks.
% If every tree edge can already be withheld in turn, keep that search.
treeBudget = 8;
cycleOrder = [];
if n>treeBudget && ~lattice && size(links,1)>2*n*(n-1)
    free = find(allowed & ~forced);
    support = jigsaw_auto.assembly.triangleSupport(links(free,:),centers,radius);
    if any(support)
        % A corroborating pair with two unit costs and half a tolerance
        % of drift counts as one additional vote in the seed ranking.
        [~,rank] = sort((1+links(free,3))./(1+4*support));
        cycleOrder = [find(forced);free(rank)];
    end
end
best = -inf;
% Rebuild from alternate cuts by withholding one of the initial tree edges.
% Limit the number of whole-board trials on large fragment collections.
omit = 0;
for attempt=1:min(n,treeBudget)+double(~isempty(cycleOrder))
    proposal = order;
    skip = 0;
    if attempt>treeBudget
        proposal = cycleOrder;
    elseif attempt>numel(omit)
        continue
    elseif attempt>1
        % Nearby windows can encode the very same pose. Withhold the
        % whole contact unless the user explicitly locked this pair.
        edge = omit(attempt);
        skip = edge;
        if ~forced(edge)
            samePair = all(links(order,1:2)==links(edge,1:2),2);
            proposal = order(~samePair);
        end
    end
    [a,t,g,tree] = grow(links,proposal,skip,inside,masks,blocked,extent);
    if attempt==1
        if lattice
            % Reconsider the least reliable cuts first. The sorted input
            % visits the most reliable edges first when growing the tree.
            tree = flipud(tree);
        end
        omit = [0;tree];
    end
    % Do not discard an entire loop because one locally attractive fit
    % accumulated drift. Recheck all contacts after the joint adjustment.
    [ids,errors] = consistent(links,a,t,g,centers,radius,allowed,double(~lattice));
    if ~all(ismember(required,links(ids,1:2),'rows'))
        continue
    end
    % Two paths can each drift by one tolerance. Use these near closures
    % only to propose a joint fit. Every accepted edge must still pass.
    nearby = [];
    if ~lattice
        nearby = consistent(links,a,t,g,centers,radius,allowed,2);
    end
    if numel(nearby)>n-numel(unique(g))
        [trial,move] = refine(links(nearby,:),a,t,g,centers,radius);
        [more,drift] = consistent(links,trial,move,g,centers,radius,allowed,1);
        if all(ismember(ids,more)) && (numel(more)>numel(ids) || sum(drift.^2)<sum(errors.^2)) && ...
                validGroups(trial,move,g,inside,masks,blocked)
            a = trial;
            t = move;
            ids = more;
            errors = drift;
        end
    end
    % Distinct, inexpensive closures corroborate a placement. Duplicate
    % windows along one cut get only one vote.
    quality = sum(1./(1+links(ids,3)+errors));
    if numel(ids)>=n && all(g==g(1))
        % A nearly full common frame corroborates at most one additional
        % contact. Open and nonrectangular outlines receive no penalty.
        rim = cell(1,n);
        for k=1:n
            points = inside{k};
            border = jigsaw_auto.pixels.perimeter(masks{k});
            rim{k} = a(k)*points(border(masks{k}))+t(k);
        end
        area = sum(4*radius(:).^2.*abs(a(:)).^2);
        quality = quality+jigsaw_auto.assembly.frameSupport(vertcat(rim{:}),area);
    end
    % A triangle proposal must close at least one real loop and
    % preserve connectivity after the usual overlap and drift checks.
    if attempt>treeBudget && (numel(ids)<=numel(tree) || ...
            (isfinite(best) && numel(unique(g))>numel(unique(groups))))
        continue
    end
    if quality>best
        best = quality;
        spin = a;
        shift = t;
        groups = g;
        edges = links(ids,:);
        residual = errors;
    end
end
if ~isfinite(best)
    error("jigsaw_auto:NoFit","The requested cuts cannot meet without overlap. Undo a lock or select another pair.");
end
end

function [a,t,g,tree] = grow(links,order,omit,inside,masks,blocked,extent)
n = numel(inside);
g = 1:n;
a = ones(1,n);
t = zeros(1,n);
tree = zeros(n-1,1);
count = 0;
for index=1:numel(order)
    k = order(index);
    i = links(k,1);
    j = links(k,2);
    if k==omit || g(i)==g(j)
        continue
    end
    left = find(g==g(i));
    right = find(g==g(j));
    spin = a(i)*complex(links(k,4),links(k,5))/a(j);
    offset = t(i)+a(i)*complex(links(k,6),links(k,7))-spin*t(j);
    trial = a;
    trial(right) = spin*a(right);
    move = t;
    move(right) = spin*t(right)+offset;
    if isempty(extent)
        overlaps = conflict(left,right,trial,move,inside,masks,blocked);
    else
        overlaps = rectangleConflict(left,right,trial,move,extent);
    end
    if overlaps
        continue
    end
    a = trial;
    t = move;
    g(right) = g(i);
    count = count+1;
    tree(count) = k;
    if count==n-1
        break
    end
end
tree = tree(1:count);
end

function bad = rectangleConflict(left,right,a,t,extent)
% Transform opposite pixel centers and count the inclusive intersection.
first = (1+1i)*a+t;
last = extent.*a+t;
width = sharedPixels(real(first),real(last),left,right);
height = sharedPixels(imag(first),imag(last),left,right);
area = real(extent).*imag(extent);
bad = any(any(interiorOverlap(width.*height,min(area(left).',area(right)))));
end

function bad = interiorOverlap(hits,smallerArea)
% Permit a thin raster rim, up to 2.5 percent of the smaller face.
bad = hits>.025*smallerArea;
end

function count = sharedPixels(first,last,left,right)
lo = min(first,last);
hi = max(first,last);
count = max(0,1+min(hi(left).',hi(right))-max(lo(left).',lo(right)));
end

function valid = validGroups(a,t,g,inside,masks,blocked)
valid = true;
for i=1:numel(g)
    others = find(g==g(i) & (1:numel(g))>i);
    if ~isempty(others) && conflict(i,others,a,t,inside,masks,blocked)
        valid = false;
        return
    end
end
end

function bad = conflict(left,right,a,t,inside,masks,blocked)
% Reject accumulated scale drift, shared interiors or a forbidden contact
% reintroduced indirectly by a third piece.
scale = abs(a([left right]));
bad = true;
if max(scale)>1.5*min(scale)
    return
end
for i=left
    for j=right
        mask = masks{i};
        forbidden = ~isempty(blocked) && ismember(sort([i j]),blocked,'rows');
        % A transformed bounding rectangle encloses every source pixel.
        % Reject disjoint rectangles before projecting an entire face.
        % Keep a full pixel of slack for rounding and the forbidden rim.
        h = size(masks{j},1);
        w = size(masks{j},2);
        corners = complex([1 w w 1],[1 1 h h]);
        bounds = (corners*a(j)+t(j)-t(i))/a(i);
        padding = 1+3*double(forbidden);
        if max(real(bounds))<1-padding || min(real(bounds))>size(mask,2)+padding || ...
                max(imag(bounds))<1-padding || min(imag(bounds))>size(mask,1)+padding
            continue
        end
        z = (inside{j}*a(j)+t(j)-t(i))/a(i);
        if forbidden
            mask = jigsaw_auto.pixels.expand(jigsaw_auto.pixels.surround(mask,[3 3]),ones(7));
            z = z+3+3i;
        end
        x = round(real(z));
        y = round(imag(z));
        take = x>=1 & x<=size(mask,2) & y>=1 & y<=size(mask,1);
        hits = nnz(mask(y(take)+(x(take)-1)*size(mask,1)));
        if interiorOverlap(hits,min(numel(inside{i}),numel(inside{j})))
            return
        end
    end
end
bad = false;
end

function [ids,errors] = consistent(links,a,t,g,centers,radius,allowed,limit)
ids = find(allowed & reshape(g(links(:,1))==g(links(:,2)),[],1));
if isempty(ids)
    errors = zeros(0,1);
    return
end
errors = discrepancy(links(ids,:),a,t,centers,radius);
keep = find(errors<=limit);
if isempty(keep)
    ids = zeros(0,1);
    errors = zeros(0,1);
    return
end
if isscalar(keep)
    ids = ids(keep);
    errors = errors(keep);
    return
end
[~,rank] = sort(links(ids(keep),3)+errors(keep));
keep = keep(rank);
[~,first] = unique(links(ids(keep),1:2),'rows','stable');
ids = ids(keep(first));
errors = errors(keep(first));
end

function error = discrepancy(edges,a,t,centers,radius)
% Compare the center and a second point one typical radius away.
i = edges(:,1);
j = edges(:,2);
a = a(:);
t = t(:);
centers = centers(:);
radius = radius(:);
delta = a(i).*complex(edges(:,4),edges(:,5))-a(j);
offset = t(i)+a(i).*complex(edges(:,6),edges(:,7))-t(j);
% Allow four raster pixels or one eighth of a radius on larger scans.
error = (abs(delta.*centers(j)+offset)+abs(delta).*radius(j))./ ...
    (abs(a(j)).*max(4,.125*radius(j)));
end

function [a,t] = refine(edges,a,t,g,centers,radius)
% Weighted least squares on two landmarks per measured contact. One
% fixed fragment removes the arbitrary similarity of each component.
n = numel(g);
count = size(edges,1);
design = zeros(2*count,2*n);
for k=1:count
    i = edges(k,1);
    j = edges(k,2);
    z = centers(j)+[-1;1]*radius(j);
    mapped = complex(edges(k,4),edges(k,5))*z+complex(edges(k,6),edges(k,7));
    design(2*k-1:2*k,[i j i+n j+n]) = [mapped -z ones(2,1) -ones(2,1)]/(1+edges(k,3));
end
[~,anchors] = unique(g);
free = true(1,2*n);
free([anchors anchors+n]) = false;
values = [a t].';
rhs = -design(:,~free)*values(~free);
matrix = design(:,free);
system = [real(matrix) -imag(matrix);imag(matrix) real(matrix)];
solution = system\[real(rhs);imag(rhs)];
half = numel(solution)/2;
values(free) = complex(solution(1:half),solution(half+1:end));
a = reshape(values(1:n),1,[]);
t = reshape(values(n+1:end),1,[]);
end
