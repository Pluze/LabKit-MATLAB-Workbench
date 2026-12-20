function result=reviewBoard(R)
% Only solver measurements feed review. Keep immutable costs for repeated edits.
result.board=R.layout;
result.image=R.image;
result.labels=R.labels;
result.blocked=zeros(0,2);
result.required=zeros(0,2);
result.matrix=[];
result.foreground=[];
if isfield(R,'preview')
    result.foreground=R.preview;
elseif isfield(R,'representatives')
    result.foreground=R.groups(1).sourceMask;
end
result.rim=[];
result.sheet=isfield(R,'inspection');
if result.sheet
    if isfield(R.inspection,'soft')
        result.shoulders=jigsaw_auto.assembly.shoulderLoss(R.inspection.soft);
    end
    result.tiles=R.inspection.tiles;
    result.masks=R.inspection.masks;
    if isfield(R,'contactCost')
        result.matrix=R.contactCost;
        result.rim=R.rimCost;
    end
else
    result.tiles=R.im;
    result.masks=R.mask;
    result.matrix=R.cost;
    result.rim=R.flat;
end
result=jigsaw_auto.assembly.describeJoins(result);
end
