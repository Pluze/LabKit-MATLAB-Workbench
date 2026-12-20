function [result,message]=reconsider(old,seam)
% Feedback is an exclusion, never a change to the measured contact costs.
pair=old.pairs(seam,:);
blocked=[old.blocked;sort(pair)];
D=old.matrix;
for k=1:size(blocked,1)
    a=4*blocked(k,1)+(-3:0);
    b=4*blocked(k,2)+(-3:0);
    D(a,b)=Inf;
    D(b,a)=Inf;
end
grid=size(old.board);
if any(all(~isfinite(D),2))
    error("jigsaw_auto:Infeasible","No available neighbor for an edge. Undo the last exclusion.");
end
% Use the original frame search width, exchanges and absolute perimeter cost.
width=1400;
candidate=jigsaw_auto.assembly.searchFrame(D,old.rim,grid,width);
if isempty(candidate)
    error("jigsaw_auto:NoBoard","No board survived the search. The previous result is unchanged.");
end
candidate=jigsaw_auto.assembly.polishFrame(candidate,D,old.rim);
if ~isequal(size(candidate),grid)
    candidate=rot90(candidate);
    candidate=candidate+mod(candidate,4)-mod(candidate-1,4);
end
result=old;
result.board=candidate;
result.blocked=blocked;
result=jigsaw_auto.assembly.describeJoins(result);
if any(ismember(sort(result.pairs,2),blocked,'rows')) || ...
        ~isequal(sort(ceil(candidate(:)/4)),(1:numel(candidate))')
    error("jigsaw_auto:NoBoard","No valid revision found. The previous board is unchanged.");
end
if old.sheet
    [result.image,result.labels]=jigsaw_auto.reconstruction.composeLayout(candidate,old.tiles,old.masks,[]);
else
    [result.image,result.labels]=jigsaw_auto.reconstruction.render(old.tiles,old.masks,candidate);
end
if old.reciprocal(seam)
    reason="Both cuts ranked each other first. Local agreement can be misleading.";
else
    reason="At least one cut had a closer match. The board used a weaker local fit.";
end
message=compose("Excluded %d + %d. %s Seam cost %.2f → %.2f at this position. Check the new board.", ...
    pair(1),pair(2),reason,old.cost(seam),result.cost(seam));
end
