function [result,message]=reconsider(old,seam,pair)
% Apply required and excluded joins without modifying measured costs.
free=isfield(old,'groups');
count=numel(old.board);
if free
    count=numel(old.groups);
end
required=old.required;
blocked=old.blocked;
if nargin==3
    validateattributes(pair,{'double'},{'size',[1 2],'integer','positive','<=',count});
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
if free
    if nargin==3 && ~ismember(sort(pair),old.candidates(:,1:2),'rows')
        error("jigsaw_auto:NoFit","No matching cut for these pieces. Check the outlines or try separate PNGs.");
    end
    result=jigsaw_auto.assembly.fragmentLayout(old.tiles,old.masks,old.candidates,required,blocked);
    result.foreground=old.foreground;
    if isfield(old,'tilt')
        result.tilt=old.tilt;
    end
    if ~isempty(result.foreground)
        result=jigsaw_auto.assembly.levelPhoto(result);
    end
    result=jigsaw_auto.assembly.turnFragments(result,old.turns);
    if isfield(old,'key')
        result.key=old.key;
        result.score=jigsaw_auto.assembly.gradeFragments(result,old.key);
    end
    removed=nnz(~ismember(old.pairs,result.pairs,'rows'));
    if nargin==3
        message=compose("Locked %d + %d.",pair(1),pair(2));
    else
        message=compose("Excluded %d + %d. ",pair(1),pair(2))+jigsaw_auto.assembly.fragmentReason(old,seam);
    end
    message=message+compose(" Removed %d · Groups %d",removed,numel(unique(result.groups)));
    return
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
    % Compare the same two board cells, even if both occupants changed.
    % Ranks count strictly cheaper opponents so ties remain explicit.
    cost=old.cost(seam);
    ranks=old.ranks(seam,:);
    if isfield(old,'shoulders') && any(old.shoulders(pair)>.10)
        reason="Distorted outline. Check Mask";
    elseif old.reciprocal(seam)
        reason="Both edges preferred this pair";
    elseif all(ranks==1)
        reason="Tied best fits";
    else
        reason=compose("Better fits exist (ranks %d, %d)",ranks(1),ranks(2));
    end
    changed=nnz(~ismember(sort(old.pairs,2),sort(result.pairs,2),'rows'));
    message=compose("Excluded %d + %d. %s. Cost %.2f → %.2f here. %d joins replaced.", ...
        pair(1),pair(2),reason,cost,result.cost(seam),changed);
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
