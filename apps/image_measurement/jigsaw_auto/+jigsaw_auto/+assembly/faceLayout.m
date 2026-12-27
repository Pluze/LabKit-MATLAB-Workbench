function result = faceLayout(faces,required,blocked,pairs,board)
% A calibrated frame already determines all four neighbor transforms.
% Preserve that lattice on edits instead of reopening a free pose graph.
n = numel(faces.tiles);
piece = ceil((1:4*n)'/4);
if nargin<4
    [pairs,board] = jigsaw_auto.assembly.faceBoard(faces,required,blocked);
end
curved = isfield(faces,'shapeCost');
% The four rotations have the same score up to roundoff. Prefer a
% horizontal frame, then the lowest corner ID as a stable display origin.
corners = [board(1,1) board(1,end) board(end,end) board(end,1)];
[height,width] = dimensions(faces.width,board);
span = [height(end) width(end)];
if span(1)>span(2)
    corners([1 3]) = inf;
elseif span(1)<span(2)
    corners([2 4]) = inf;
end
[~,first] = min(corners);
board = jigsaw_auto.assembly.turnBoard(board,first-1);
if isfield(faces,'stems')
    % The board records its top edge. Read the right edge after each
    % candidate quarter-turn and require two norms of signed support.
    top = board(:)-1;
    east = top-mod(top,4)+mod(top+(1:4),4)+1;
    votes = faces.stems(east);
    [strength,turn] = max(sum(votes,1)./max(eps,sqrt(sum(votes.^2,1))));
    faces.readingCue = strength>2;
    if faces.readingCue
        board = jigsaw_auto.assembly.turnBoard(board,turn-1);
    end
end
axis = faces.faceAxis;
width = faces.width;
measured = zeros(size(pairs,1),1);
if curved
    mismatch = faces.profile(pairs(:,1),:)+fliplr(faces.profile(pairs(:,2),:));
    measured = median(abs(mismatch),2);
end
normal = reshape((axis.*[1 1i -1 -1i]).',[],1);
origin = zeros(n,1);
for k=1:n
    [y,x] = find(faces.masks{k});
    origin(k) = complex(mean(x),mean(y));
end
[i,j] = find(piece<piece.' & isfinite(faces.matrix));
spin = -normal(i)./normal(j);
if size(width,1)>1
    depth = reshape([width width].',[],1);
    step = (depth(i)+depth(j))/2;
else
    step = reshape(width(1+mod(i-1,numel(width))),[],1);
end
delta = origin(piece(i))+step.*normal(i)-spin.*origin(piece(j));
index = i+4*n*(j-1);
cost = faces.matrix(index);
if curved
    cost = cost.*exp(faces.shapeCost(index));
end
links = [piece(i) piece(j) cost real(spin) imag(spin) real(delta) imag(delta)];
[chosen,which] = ismember([i j],sort(pairs,2),'rows');
[primary,order] = sortrows(links(chosen,:),3);
seams = which(chosen);
result = faces;
result.candidates = [primary;sortrows(links(~chosen,:),3)];
result.pairs = primary(:,1:2);
result.cost = primary(:,3);
result.board = [];
result.residual = measured(seams(order));
result.reciprocal = false(size(result.cost));
result.foreground = [];
result.turns = 0;
result.groups = ones(1,n);
result.required = required;
result.blocked = blocked;
centers = zeros(1,n);
rotation = zeros(1,n);
[height,width] = dimensions(faces.width,board);
x = (width(1:end-1)+width(2:end)+1)/2;
y = (height(1:end-1)+height(2:end)+1)/2;
for k=1:n
    [row,column] = ind2sub(size(board),k);
    id = piece(board(k));
    centers(id) = complex(x(column),y(row));
    rotation(id) = -1i/normal(board(k));
end
result.centers = centers;
result.rotation = rotation;
result.shift = centers-origin.'.*rotation;
result.scale = ones(1,n);
result.sheetSize = round([height(end) width(end)]);
if curved
    [result.image,result.labels] = jigsaw_auto.assembly.paintFaces(result,result.sheetSize,false);
else
    [result.image,result.labels] = paintSquares(faces,board,origin,rotation);
end
end

function [image,labels] = paintSquares(faces,board,origin,rotation)
% Render each destination cell exactly once. Sampling stops one
% pixel inside the face, avoiding the mixed table/print boundary.
[height,width] = dimensions(faces.width,board);
frame = round([height(end) width(end)]);
image = zeros([frame 3],'single');
labels = zeros(frame,'uint32');
for k=1:numel(board)
    [row,column] = ind2sub(size(board),k);
    id = ceil(board(k)/4);
    [rows,y] = gridPoints(row,height);
    [cols,x] = gridPoints(column,width);
    z = origin(id)+(x+1i*y.')/rotation(id);
    labels(rows,cols) = id;
    % A shared row or column can extend beyond a clipped tile's raster.
    image(rows,cols,:) = jigsaw_auto.assembly.samplePhoto(faces.tiles{id},z);
end
end

function [height,width] = dimensions(dims,board)
% The pose identifies the outward normal at the top of a cell.
if size(dims,1)>1
    % Every member of a row measures its height. A single clipped
    % fragment must not move every downstream cut in that row.
    deep = reshape([dims dims].',[],1);
    wide = reshape(dims(:,[2 1 2 1]).',[],1);
    height = [0 cumsum(median(deep(board),2).')];
    width = [0 cumsum(median(wide(board),1))];
else
    height = (0:size(board,1))*dims(1+mod(board(1)-1,numel(dims)));
    width = (0:size(board,2))*dims(1+mod(board(1),numel(dims)));
end
end

function [ids,positions] = gridPoints(index,width)
% Use cumulative cuts, not repeated rounding of a fractional step.
start = width(index);
ids = round(start)+1:round(width(index+1));
width = width(index+1)-start;
positions = max(1.5,min(width-.5,ids-start))-(width+1)/2;
end
