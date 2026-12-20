function [local,gradient]=areaPlane(xy,areas)
% For a pinhole view, projected area scales as inverse depth cubed.
% The cube root should therefore be affine in image coordinates.
local=[];gradient=[];
if numel(areas)<10,return,end
base=median(areas);
Z=[ones(numel(areas),1) xy];
target=(areas(:)/base).^(1/3);
valid=target>.68 & target<1.48;
for pass=1:4
    if nnz(valid)<8 || rank(Z(valid,:))<3,return,end
    b=Z(valid,:)\target(valid);
    predicted=Z*b;
    valid=abs(predicted-target)<.085;
end
% Require substantial variation and a consensus tighter than the flat model.
if nnz(valid)<.7*numel(areas) || min(predicted)<.55 || max(predicted)>1.7 || ...
        (max(predicted)-min(predicted))<.19 || median(abs(predicted-target))>.55*median(abs(target-1))
    return
end
local=base*predicted.^3;
gradient=b(2:3)/b(1);
end
