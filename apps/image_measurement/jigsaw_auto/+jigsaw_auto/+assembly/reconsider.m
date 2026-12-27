function [result,message]=reconsider(old,seam,pair)
% Apply required and excluded joins without modifying measured costs.
free=isfield(old,'groups');
count=nnz(old.board);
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
    % The current solution already satisfies this additional constraint.
    % Preserve its calibrated plane, rotation and measured seam evidence.
    if ismember(sort(pair),sort(old.pairs,2),'rows')
        result = old;
        result.required = required;
        message = compose("Locked %d + %d. Layout unchanged.",pair(1),pair(2));
        return
    end
else
    pair=old.pairs(seam,:);
    if ismember(sort(pair),required,'rows')
        error("jigsaw_auto:Conflict","Undo the required join before excluding it.");
    end
    blocked=[blocked;sort(pair)];
end
if free
    candidates = old.candidates;
    if isfield(old,'sheetSize') && ~isfield(old,'faceAxis')
        % Changing a sheet contact may invalidate the whole two-edge
        % model. Measure free contacts on its calibrated tiles on demand.
        alternatives = jigsaw_auto.assembly.fragmentCandidates( ...
            old.tiles,old.masks,1,true(1,count),5);
        candidates = [candidates;alternatives];
    end
    if nargin==3 && ~ismember(sort(pair),candidates(:,1:2),'rows')
        error("jigsaw_auto:NoFit","No matching cut for these pieces. Check the outlines or try separate PNGs.");
    end
    if isfield(old,'stripPath')
        result = jigsaw_auto.assembly.stripLayout(old.tiles,old.masks,old.stripPath,required,blocked);
    elseif isfield(old,'faceAxis')
        result = jigsaw_auto.assembly.faceLayout(old,required,blocked);
    else
        result = jigsaw_auto.assembly.fragmentLayout(old.tiles,old.masks,candidates,required,blocked);
    end
    result.foreground=old.foreground;
    if isfield(old,'tilt')
        result.tilt=old.tilt;
    end
    if ~isempty(result.foreground) && ~isfield(result,'faceAxis')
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
if old.sheet
    candidate = jigsaw_auto.assembly.fitOccupancy(D,old.rim,grid,width,required);
else
    candidate = jigsaw_auto.assembly.searchFrame(D,old.rim,grid,width,required);
end
if isempty(candidate)
    error("jigsaw_auto:NoBoard","No board survived the search. The previous result is unchanged.");
end
if ~old.sheet || ~isempty(required)
    polished = jigsaw_auto.assembly.polishFrame(candidate,D,old.rim);
    if satisfies(polished,required)
        candidate = polished;
    end
end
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
        ~isequal(sort(ceil(candidate(candidate>0)/4)),(1:count)')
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
    % A moved vacancy changes the order of occupied seams. Only
    % compare the prior cells when both still have a face.
    [present,at] = ismember(old.joins(seam,:),result.joins,'rows');
    if present
        detail = compose("Cost %.2f → %.2f here.",cost,result.cost(at));
    else
        detail = "A slot here is now empty.";
    end
    message=compose("Excluded %d + %d. %s. %s %d joins replaced.", ...
        pair(1),pair(2),reason,detail,changed);
end
if isfield(old,'truth')
    result.score=jigsaw_auto.assembly.grade(candidate,old.truth);
    message=message+" · "+result.score.summary;
end
end

function ok=satisfies(board,pairs)
[row,col,pose]=find(board);
ids=ceil(pose/4);
coords=zeros(nnz(board),2);
coords(ids,:)=[row col];
ok=all(sum(abs(coords(pairs(:,1),:)-coords(pairs(:,2),:)),2)==1);
end
