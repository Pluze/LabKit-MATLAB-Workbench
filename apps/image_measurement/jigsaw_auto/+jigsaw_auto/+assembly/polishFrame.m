function layout = polishFrame(layout,cost,rim)
% Independent checkerboard assignment followed by the best exchange
% across both parities. Vacancies acquire temporary identities with
% zero interaction. The last price column is the exterior of the board.
count = numel(layout);
poses = 4*count;
measured = numel(rim);
if measured<poses
    layout(layout==0) = measured+1:4:poses;
    cost(poses,poses) = 0;
    rim(poses,1) = 0;
end
rates = [cost rim];
[y,x] = ndgrid(1:size(layout,1),1:size(layout,2));
step = size(layout,1);
slot = (1:count).';
near = slot+[-1 step 1 -step];
boundary = [y(:)==1 x(:)==size(layout,2) y(:)==step x(:)==1];
near(boundary) = count+1;
states = (1:poses).';
sides = states+mod(states-1+(0:3),4)-mod(states-1,4);
for sweep=1:8
    previous = layout;
    for parity=0:1
        cells = find(mod(x(:)+y(:),2)==parity);
        if isempty(cells)
            continue
        end
        ids = ceil(layout(cells)/4);
        facing = neighbors(layout,sides,near);
        [price,move] = seats(sides,rates,facing(cells,:),count);
        pairs = jigsaw_auto.assembly.assignRows(price(ids,:));
        chosen = sub2ind(size(move),ids(pairs(:,1)),pairs(:,2));
        layout(cells(pairs(:,2))) = move(chosen);
    end
    layout = exchange(layout,sides,rates,near);
    if isequal(layout,previous)
        break
    end
end
layout(layout>measured) = 0;
end

function facing = neighbors(board,sides,near)
current = [sides(board(:),[3 4 1 2]);repmat(size(sides,1)+1,1,4)];
facing = current(near+(0:3)*size(current,1));
end

function [price,move,current] = seats(sides,rates,facing,count)
% Every placement cost is a sum over four observed neighbors or rims.
amount = zeros(4*count,size(facing,1));
for k=1:4
    amount = amount+rates(sides(:,k),facing(:,k));
end
[price,turn] = min(reshape(amount,4,[]),[],1);
price = reshape(price,count,[]);
move = reshape(turn,count,[])+4*(0:count-1).';
current = amount;
end

function board = exchange(board,sides,rates,near)
% Remote slots can choose turns independently. Only adjacent slots
% require a joint trial of all sixteen relative turns.
count = numel(board);
facing = neighbors(board,sides,near);
[price,move,current] = seats(sides,rates,facing,count);
original = reshape(current(board(:)+4*count*(0:count-1).'),[],1);
piece = ceil(board(:)/4);
cost = price(piece,:)-original.';
pose = move(piece,:);
gain = cost+cost.';
gain(1:count+1:end) = inf;
for side=2:3
    a = find(near(:,side)<=count);
    b = near(a,side);
    if isempty(a)
        continue
    end
    opposite = mod(side+1,4)+1;
    left = 4*(piece(b).'-1)+(1:4).';
    right = 4*(piece(a).'-1)+(1:4).';
    u = local(left,a,side,facing,sides,rates);
    v = local(right,b,opposite,facing,sides,rates);
    one = reshape(sides(left(:),side),4,1,[]);
    two = reshape(sides(right(:),opposite),1,4,[]);
    shared = rates(one+(two-1)*4*count);
    total = reshape(u,4,1,[])+reshape(v,1,4,[])+shared;
    [best,k] = min(reshape(total,16,[]),[],1);
    old = rates(facing(b,opposite)+(facing(a,side)-1)*4*count);
    index = a+(b-1)*count;
    gain(index) = best(:)-original(a)-original(b)+old;
    gain(b+(a-1)*count) = inf;
    first = mod(k-1,4)+1;
    second = floor((k-1)/4)+1;
    pose(index) = right(second+4*(0:numel(b)-1));
    pose(b+(a-1)*count) = left(first+4*(0:numel(a)-1));
end
[delta,k] = min(gain(:));
if delta< -1e-7
    [a,b] = ind2sub(size(gain),k);
    board(a) = pose(b,a);
    board(b) = pose(a,b);
end
end

function value = local(candidates,slots,shared,facing,sides,rates)
value = zeros(size(candidates));
for k=1:4
    if k~=shared
        edge = reshape(sides(candidates(:),k),size(candidates));
        value = value+rates(edge+size(sides,1)*(facing(slots,k).'-1));
    end
end
end
