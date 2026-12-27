function [pairs,board] = faceBoard(faces,required,blocked)
% Compare all admissible aspect ratios using one total seam loss.
n = numel(faces.faceAxis);
piece = ceil((1:4*n)'/4);
sides = 2:floor(sqrt(n));
sides = sides(mod(n,sides)==0);
if isempty(sides)
    error("jigsaw_auto:NoFit","These pieces cannot fill a rectangular frame. Check for missing or touching pieces.");
end
loss = jigsaw_auto.assembly.contactEvidence(faces.matrix);
if isfield(faces,'shapeCost')
    loss = loss+faces.shapeCost;
end
for k=1:size(blocked,1)
    a = piece==blocked(k,1);
    b = piece==blocked(k,2);
    loss(a,b) = inf;
    loss(b,a) = inf;
end
if isfield(faces,'rim')
    % Boundaries inferred from a common rectangle can interrupt the
    % photo. Use their exterior cost when testing the frame.
    shapes = [sides.' n./sides.'];
    board = jigsaw_auto.assembly.fitOccupancy(loss,faces.rim,shapes,144,required);
    pairs = zeros(0,2);
    if ~isempty(board)
        side = @(p,k) p+mod(p-1+k,4)-mod(p-1,4);
        east = side(board(:,1:end-1),1);
        west = side(board(:,2:end),3);
        north = board(2:end,:);
        south = side(board(1:end-1,:),2);
        pairs = [east(:) west(:);south(:) north(:)];
    end
else
    [pairs,board] = jigsaw_auto.assembly.boardPairs(loss,sides,zeros(4*n,1),loss,required);
end
if isempty(board) || ~all(ismember(required,sort(ceil(pairs/4),2),'rows'))
    error("jigsaw_auto:NoFit","The selected joins cannot share a rectangular frame. Undo a lock or select another pair.");
end
end
