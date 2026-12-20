function [result,message]=reconsider(old,seam,pair)
% Apply required and excluded joins without modifying measured costs.
required=old.required;
blocked=old.blocked;
if nargin==3
    validateattributes(pair,{'double'},{'size',[1 2],'integer','positive','<=',numel(old.board)});
    if pair(1)==pair(2) || ismember(sort(pair),blocked,'rows')
        error("jigsaw_auto:Conflict","Choose two different pieces that are not excluded.");
    end
    required=unique([required;sort(pair)],'rows');
else
    pair=old.pairs(seam,:);
    if ismember(sort(pair),required,'rows')
        error("jigsaw_auto:Conflict","Undo the required join before excluding it.");
    end
    blocked=[blocked;sort(pair)];
end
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
candidate=jigsaw_auto.assembly.searchFrame(D,old.rim,grid,width,required);
if isempty(candidate)
    error("jigsaw_auto:NoBoard","No board survived the search. The previous result is unchanged.");
end
polished=jigsaw_auto.assembly.polishFrame(candidate,D,old.rim);
if satisfies(polished,required),candidate=polished;end
% A global turn does not change any contact. Preserve the display frame.
reference=old.board;
if isfield(old,'truth'),reference=old.truth;end
alignment=jigsaw_auto.assembly.grade(candidate,reference);
candidate=jigsaw_auto.assembly.turnBoard(candidate,alignment.turns);
result=old;
result.board=candidate;
result.blocked=blocked;
result.required=required;
result=jigsaw_auto.assembly.describeJoins(result);
if ~satisfies(candidate,required) || any(ismember(sort(result.pairs,2),blocked,'rows')) || ...
        ~isequal(sort(ceil(candidate(:)/4)),(1:numel(candidate))')
    error("jigsaw_auto:NoBoard","No valid revision found. The previous board is unchanged.");
end
if old.sheet
    [result.image,result.labels]=jigsaw_auto.reconstruction.composeLayout(candidate,old.tiles,old.masks,[]);
else
    [result.image,result.labels]=jigsaw_auto.reconstruction.render(old.tiles,old.masks,candidate);
end
if nargin==3
    message=compose("Required %d + %d · %d joins locked",pair(1),pair(2),size(required,1));
else
    if old.reciprocal(seam)
        reason="Both cuts ranked each other first. Local agreement can be misleading.";
    else
        reason="At least one cut had a closer match. The board used a weaker local fit.";
    end
    message=compose("Excluded %d + %d. %s Seam cost %.2f → %.2f at this position. Check the new board.", ...
        pair(1),pair(2),reason,old.cost(seam),result.cost(seam));
end
if isfield(old,'truth')
    result.score=jigsaw_auto.assembly.grade(candidate,old.truth);
    message=message+" · "+result.score.summary;
end
end

function ok=satisfies(board,pairs)
[row,col]=find(true(size(board)));
ids=ceil(board(:)/4);
coords=zeros(numel(board),2);
coords(ids,:)=[row col];
ok=all(sum(abs(coords(pairs(:,1),:)-coords(pairs(:,2),:)),2)==1);
end
