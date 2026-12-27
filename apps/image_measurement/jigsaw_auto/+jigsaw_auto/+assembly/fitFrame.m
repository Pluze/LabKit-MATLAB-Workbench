function [layout,support,cost,rim] = fitFrame(images,masks,profile,grid,width,contacts,observation)
% Price each physical observation once. Frame shape, occupancy and pose
% compete on the same scale, including the grouping from the first pass.
[cost,rim] = jigsaw_auto.matching.tabCosts(images,masks,profile,observation);
% Preserve measured contacts within a rigid block. Their two endpoints
% carry at least as much evidence as two straight external boundaries.
for k=1:size(contacts,1)
    i = contacts(k,1);
    j = contacts(k,2);
    cost(i,j) = min([cost(i,j) min(cost(i,:)) min(cost(j,:)) -6]);
    cost(j,i) = cost(i,j);
    rim([i j]) = 0;
end
layout = jigsaw_auto.assembly.fitOccupancy(cost,rim,grid,width,[]);
if ~isempty(layout)
    layout = jigsaw_auto.assembly.orientFrame(layout);
end
[~,mate] = min(cost,[],2);
support = jigsaw_auto.assembly.layoutSupport(layout,mate);
end
