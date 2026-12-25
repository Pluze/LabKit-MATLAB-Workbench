function [rotation,shift,regular] = curvedFrame(images,masks,centers,radius,links)
% Propose a common frame for comparable curved pieces. The frame supplies
% a starting pose only. Final contacts must come from measured contours.
rotation = [];
shift = [];
regular = [];
n = numel(masks);
sides = 2:floor(sqrt(n));
sides = sides(mod(n,sides)==0);
pitch = median(2*radius);
% A half-side ambiguity would assign a neighbor to the wrong row.
if isempty(sides) || any(abs(2*radius-pitch)>pitch/4)
    return
end
[distance,rim,axis] = profiles(images,masks,centers,radius);
normal = reshape((axis.*[1 1i -1 -1i]).',[],1);
% One unit of local disagreement costs half a raster pixel. A missing
% pose costs a full three-pixel refit band, not an impossible crossing.
distance = distance+.5*poseCosts(links,centers(:),axis,normal,pitch);
[edges,board] = jigsaw_auto.assembly.boardPairs(distance,sides,rim);
pairs = sort(ceil(edges/4),2);
[y,x] = ndgrid(1:size(board,1),1:size(board,2));
pieces = ceil(board/4);
position = zeros(1,n);
rotation = position;
position(pieces) = complex(x,y)*pitch;
rotation(pieces) = -1i./normal(board);
% Equivalent traversals can differ by a global quarter turn.
% Fix the frame relative to the first observed face before rasterization.
turns = [1 -1i -1 1i];
frame = turns(1+mod(round(angle(rotation(1))*2/pi),4));
rotation = rotation*frame;
position = position*frame;
shift = position-rotation.*centers;
[rotation,shift] = jigsaw_auto.assembly.alignSeams( ...
    masks,pairs,rotation,shift,centers,radius,true);
% If a typical edge follows a pixel row to within one pixel at its
% end, both raster boundaries can lose the same half pixel. On oblique
% edges the sampling phase varies, so allow only half that correction.
rimDrift = pitch/2*abs(angle(axis.^4))/4;
allowance = .5;
if median(rimDrift)<=1
    allowance = 1;
end
upper = jigsaw_auto.assembly.qtl(2*radius,.9);
if upper>=pitch+allowance
    regular = position*((pitch+allowance)/pitch)-rotation.*centers;
end
end

function [distance,rim,axis] = profiles(images,masks,centers,radius)
n = numel(masks);
axis = zeros(n,1);
% Sample the middle three quarters of each side, avoiding corner turns.
samples = linspace(-.38,.38,25);
height = zeros(4*n,numel(samples));
color = zeros(4*n,numel(samples),3);
for k=1:n
    mask = masks{k};
    [y,x] = find(mask);
    % The fourth moment resolves a square up to the four searched turns.
    axis(k) = exp(1i*angle(-mean((complex(x,y)-centers(k)).^4))/4);
    outline = jigsaw_auto.assembly.cutOutline(mask)-centers(k);
    rgb = reshape(labkit.image.im2double(images{k}),[],3);
    for side=1:4
        direction = axis(k)*1i^(side-1);
        row = 4*(k-1)+side;
        z = outline(:)/direction;
        % Prefer the outward crossing within a narrow strip. Read two
        % pixels inside it to reduce camera background contamination.
        [~,idx] = min(abs(imag(z)-samples*2*radius(k))-.12*real(z),[],1);
        height(row,:) = real(z(idx));
        p = centers(k)+outline(idx)-2*direction;
        column = max(1,min(size(mask,2),round(real(p))));
        line = max(1,min(size(mask,1),round(imag(p))));
        color(row,:,:) = rgb(line+size(mask,1)*(column-1),:);
    end
end
% Remove offset and slope before comparing complementary deviations.
bend = height-mean(height,2);
bend = bend-(bend*samples')*samples/sum(samples.^2);
rim = sqrt(mean(bend.^2,2));
reverse = reshape(flip(color,2),4*n,[]);
color = reshape(color,4*n,[]);
distance = zeros(4*n);
for j=1:4*n
    gap = sqrt(mean((bend+fliplr(bend(j,:))).^2,2));
    contrast = sqrt(mean((color-reverse(j,:)).^2,2));
    % One sixth of the RGB range has the weight of a pixel of shape.
    distance(:,j) = gap+6*contrast;
end
piece = ceil((1:4*n)/4);
distance(piece==piece.') = inf;
end

function cost = poseCosts(links,centers,axis,normal,pitch)
i = links(:,1);
j = links(:,2);
spin = complex(links(:,4),links(:,5));
delta = spin.*centers(j)+complex(links(:,6),links(:,7))-centers(i);
% All measured turns compete for the two facing sides. Penalize drift
% at both the center and the rim using the four-pixel contact tolerance.
left = (i-1)*4+mod(round(angle(delta./axis(i))*2/pi),4)+1;
right = (j-1)*4+mod(round(angle(-delta./spin./axis(j))*2/pi),4)+1;
drift = abs(delta-pitch*normal(left))+pitch/2*abs(spin.*normal(right)+normal(left));
value = links(:,3)+drift/4;
cost = 6*ones(numel(normal),numel(normal));
for k=1:numel(value)
    if value(k)<cost(left(k),right(k))
        cost(left(k),right(k)) = value(k);
        cost(right(k),left(k)) = value(k);
    end
end
end
