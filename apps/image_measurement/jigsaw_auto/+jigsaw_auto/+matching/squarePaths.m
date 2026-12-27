function closure = squarePaths(probability)
% Turn left three times from a possible contact. A direct mate never
% participates in its own verification, even in another orientation.
count = size(probability,1);
edge = (1:count).';
same = ceil(edge/4)==ceil(edge.'/4);
previous = edge-1+4*(mod(edge,4)==1);
next = edge+1-4*(mod(edge,4)==0);
step = probability(previous,:);
two = step*step;
back = two.*same;
% Remove A-B-A-D and A-B-C-B, adding A-B-A-B back exactly once.
% The intersection only involves the four sides of A and B.
paths = (two-back)*step-step*back;
turns = edge-mod(edge-1,4)+mod(edge-1+(0:3),4);
for a=1:4
    first = step(:,turns(:,a));
    for b=1:4
        middle = step(turns(:,a),turns(:,b)).';
        paths = paths+first.*middle.*step(turns(:,b),:);
    end
end
% Compare with a walk returning to a random side. A supported square
% on either side can guide the search, including on an incomplete board.
closure = log1p(count*max(0,paths(:,next)));
end
