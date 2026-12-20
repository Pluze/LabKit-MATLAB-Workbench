function [L,report]=reviewPhoto(L,C,E)
% Adapt measured photo contours to the same sparse review as rectified sheets.
[cost,idx]=mink(C,min(8,size(C,2)),2);
colors=cat(3,E.color);
A=reshape(colors,[],numel(E))';B=reshape(flip(colors,1),[],numel(E))';
[L,report]=jigsaw_auto.assembly.reviewLayout(L,idx,cost,idx(:,1),A,B);
end
