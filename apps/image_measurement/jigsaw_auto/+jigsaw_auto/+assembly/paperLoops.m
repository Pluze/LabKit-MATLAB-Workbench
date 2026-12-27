function supported = paperLoops(links,extent)
% A faint cut may be corroborated by an exact triangle or quadrilateral.
% Index all two-edge paths by the rigid motion between their endpoints.
% Never construct the full piece-by-piece matrix of a shredded page.
n = size(links,1);
supported = false(n,1);
if n<3
    return
end
a = links(:,1);
b = links(:,2);
rotation = complex(links(:,4),links(:,5));
center = (extent+1+1i)/2;
delta = complex(links(:,6),links(:,7))+rotation.*center(b)-center(a);
% Each row below maps a neighbor into its common middle piece.
owner = [a;b];
[middle,order] = sort(owner);
other = [b;a];
spin = [rotation;1./rotation];
step = [delta;-delta./rotation];
% A repeated profile can nominate a large crowd at one hub.
% Budget four candidates per possible face pairing (4 by 4).
% Keep the cheapest contacts across all faces in that budget.
degree = accumarray(middle,1,[numel(extent) 1]);
rank = (1:numel(middle)).'-reshape(repelem(cumsum(degree)-degree,degree),[],1);
limit = 4*4^2;
order = order(rank<=limit);
middle = middle(rank<=limit);
degree = min(degree,limit);
start = cumsum(degree)-degree;
count = degree(middle);
first = reshape(repelem((1:numel(middle)).',count),[],1);
last = (1:numel(first)).'-reshape(repelem(cumsum(count)-count,count),[],1)+start(middle(first));
first = order(first);
last = order(last);
forward = other(first)<other(last);
first = first(forward);
last = last(forward);
left = other(first);
right = other(last);
motion = spin(last)./spin(first);
move = (step(last)-step(first))./spin(first);
% Competing neighbors can occupy the same physical slot. The farther
% center must clear the other box on at least one axis.
p = extent(left);
q = extent(right).*motion;
clearance = 2*abs(real(move))>max(real(p),abs(real(q))) | ...
    2*abs(imag(move))>max(imag(p),abs(imag(q)));
direct = [a b real(rotation) imag(rotation) real(delta) imag(delta)];
paths = [left right real(motion) imag(motion) real(move) imag(move)];
[~,~,id] = unique([direct;paths(clearance,:)],'rows');
first = first(clearance);
last = last(clearance);
via = id(n+1:end);
direct = id(1:n);
% Both paths of a quadrilateral must pass through different pieces
% on opposite sides of its diagonal. A direct edge closes a triangle.
hub = owner(first);
side = imag(conj(step(first)).*step(last));
hasEdge = false(max(id),1);
hasEdge(direct) = true;
closed = hasEdge(via) | (side>0 & opposite(via,hub,side<0,max(id))) | ...
    (side<0 & opposite(via,hub,side>0,max(id)));
supported(mod([first(closed);last(closed)]-1,n)+1) = true;
counts = accumarray(id,1);
supported = supported | counts(direct)>1;
end

function ok = opposite(id,hub,side,n)
% A single middle piece with two possible poses is not a second vote.
lo = accumarray(id(side),hub(side),[n 1],@min);
hi = accumarray(id(side),hub(side),[n 1],@max);
ok = hi(id)>0 & (lo(id)~=hub | hi(id)~=hub);
end
