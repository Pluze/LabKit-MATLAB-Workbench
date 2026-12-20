function result = reviewSheet(result,path,progress,live)
% Review the selected photograph once, after the mask and scale searches.
% A broken shoulder often exposes a clipped or fused tile even when the
% number of centers happens to factor into a plausible rectangle.
count = size(result.centers,1);
compact = jigsaw_auto.assembly.compactGrid(count);
clipped = max(jigsaw_auto.assembly.shoulderLoss(result.inspection.soft));
% When fewer than one join in four is reciprocal, a plausible piece
% count alone is weak evidence for accepting the first mask.
if ~compact || clipped>.10 || support(result)<.25
    progress('Checking fine detail around disputed outlines');
    mask = jigsaw_auto.sourceFiles.detailMask(jigsaw_auto.pixels.bytes(imread(path)));
    other = jigsaw_auto.assembly.largeSheet(path,progress,@(~)[],live,[],[], ...
        'auto',false,struct('mask',mask));
    % A local repair should leave at least five sixths of the count
    % intact. Larger jumps can turn background texture into a new grid.
    if isfield(other,'frameSupport') && abs(size(other.centers,1)-count)<=count/6 && ...
            jigsaw_auto.assembly.compactGrid(size(other.centers,1))
        % Equal or lower counts need stronger shape and contact evidence.
        % More pieces must improve both when the first grid is plausible.
        added = size(other.centers,1)>count;
        loss = max(jigsaw_auto.assembly.shoulderLoss(other.inspection.soft));
        clearer = loss<clipped/2 && support(other)>support(result);
        restored = added && loss<clipped && support(other)>support(result);
        if (~compact && added) || clearer || restored
            result = other;
        end
    end
end
if ~isfield(result,'frameSupport') || any(result.layout(:)==0)
    return
end
progress('Checking contacts around neighboring squares');
[candidate,gain,links] = jigsaw_auto.assembly.loopProposal( ...
    result.layout,result.contactCost,result.rimCost);
% Allow only a small increase in raw log cost per additional mutual
% first choice. A wholesale rearrangement needs at least two new mutual
% contacts for each one it breaks (net gain at least the number lost).
allowance = .6;
if links<=0 || gain < -allowance*links
    return
end
[~,mate] = min(result.contactCost,[],2);
before = mutualEdges(result.layout,mate);
after = mutualEdges(candidate,mate);
if links<nnz(~ismember(before,after))
    return
end
result.layout = candidate;
result.frameSupport = result.frameSupport+links;
result.support = result.frameSupport;
data = result.inspection;
if isfield(result,'residual')
    result.residual = jigsaw_auto.matching.seamResidual(candidate,double(data.soft),data.tiles);
end
[result.image,result.labels] = jigsaw_auto.reconstruction.composeLayout( ...
    candidate,data.tiles,data.masks,live);
end

function edges = mutualEdges(board,mate)
% Identify each undirected join by the smaller of its two edge IDs.
contacts = jigsaw_auto.assembly.describeJoins(struct('board',board,'matrix',[]));
pairs = contacts.edges;
mutual = mate(pairs(:,1))==pairs(:,2) & mate(pairs(:,2))==pairs(:,1);
edges = min(pairs(mutual,:),[],2);
end

function fraction = support(sheet)
fraction = 0;
if isfield(sheet,'frameSupport')
    fraction = sheet.frameSupport/(2*numel(sheet.layout)-sum(size(sheet.layout)));
end
end
