function [cuts,key,adjacent,art] = scatteredFaces()
% Eleven uneven cells with an interior junction and no common grid.
sites = [16+15i 65+18i 109+24i 163+17i 29+54i 84+63i 142+71i ...
    17+102i 54+110i 110+100i 158+108i];
[x,y] = meshgrid(1:181,1:124);
[~,owner] = min(abs(x+1i*y-reshape(sites,1,1,[])),[],3);
a = [reshape(owner(1:end-1,:),[],1);reshape(owner(:,1:end-1),[],1)];
b = [reshape(owner(2:end,:),[],1);reshape(owner(:,2:end),[],1)];
adjacent = unique(sort([a b],2),'rows');
adjacent = adjacent(adjacent(:,1)~=adjacent(:,2),:);
art = cat(3,x/208,y/144,.4+.28*sin((x+y)/18));
order = [5 2 11 3 6 8 7 1 10 4 9];
turn = [1 0 3 1 2 0 1 3 0 2 1];
photo = ones(274,370,3)*.93;
centers = zeros(1,numel(order));
for k=1:numel(order)
    piece = owner==order(k);
    [row,col] = find(piece);
    centers(k) = complex(mean(col),mean(row));
    rows = min(row):max(row);
    cols = min(col):max(col);
    mask = rot90(piece(rows,cols),turn(k));
    tile = rot90(art(rows,cols,:),turn(k));
    tile(repmat(~mask,1,1,3)) = .93;
    left = 8+90*mod(k-1,4);
    top = 7+90*floor((k-1)/4);
    photo(top+(0:size(mask,1)-1),left+(0:size(mask,2)-1),:) = tile;
    cuts.images{k} = tile;
    cuts.masks{k} = mask;
    cuts.origins(k,:) = [1 left top];
end
cuts.frame = size(photo,[1 2]);
cuts.photo = photo;
cuts.shoulders = [];
key = struct('rotation',1i.^turn,'centers',centers,'pitch',45);
[~,inverse] = sort(order);
adjacent = sort(inverse(adjacent),2);
end
