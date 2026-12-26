function support = triangleSupport(links,centers,radius)
% Compare each direct similarity with a two-hop path through another
% fragment. Work in centroid coordinates so crop origins cancel.
n = numel(centers);
centers = centers(:);
radius = radius(:);
count = size(links,1);
support = zeros(count,1);
if count<3
    return
end
i = links(:,1);
j = links(:,2);
spin = complex(links(:,4),links(:,5));
shift = complex(links(:,6),links(:,7))+spin.*centers(j)-centers(i);
% Keep three competing poses per pair. Reverse each measurement exactly.
% The bounded table avoids a dense matrix over all window combinations.
depth = 3;
table = zeros(n*n,depth);
used = zeros(n*n,1);
for k=1:count
    pair = i(k)+n*(j(k)-1);
    if used(pair)<depth
        used(pair) = used(pair)+1;
        table(pair,used(pair)) = k;
        table(j(k)+n*(i(k)-1),used(pair)) = count+k;
    end
end
spin = [spin;1./spin];
shift = [shift;-shift./spin(1:count)];
cost = [links(:,3);links(:,3)];
% One vote per intermediate piece. Duplicate windows on one edge
% cannot earn extra support. Allow the same two-path drift as refinement.
for mid=1:n
    left = table(i+n*(mid-1),:);
    right = table(mid+n*(j-1),:);
    take = find(left(:,1)>0 & right(:,1)>0);
    if isempty(take)
        continue
    end
    best = zeros(numel(take),1);
    scale = max(4,.125*radius(i(take)));
    for u=1:depth
        a = left(take,u);
        for v=1:depth
            b = right(take,v);
            rows = find(a>0 & b>0);
            if isempty(rows)
                continue
            end
            x = a(rows);
            y = b(rows);
            z = take(rows);
            move = shift(x)+spin(x).*shift(y)-shift(z);
            turn = spin(x).*spin(y)-spin(z);
            drift = (abs(move)+radius(j(z)).*abs(turn))./scale(rows);
            vote = max(0,1-drift/2)./(1+cost(x)+cost(y));
            best(rows) = max(best(rows),vote);
        end
    end
    support(take) = support(take)+best;
end
end
