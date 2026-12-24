function [result,selected] = photoFragments(cuts,rim,advance)
% Compare color transitions and a region model without mixing their
% contacts. Keep the original camera mask of the winning reconstruction.
if nargin<3
    advance = @(~)[];
end
selected = cuts;
strips = jigsaw_auto.assembly.stripPlane(cuts);
if ~isempty(strips)
    strips.foreground = cameraMask(cuts);
    result = strips;
    return
end
if ~isempty(cuts.shoulders)
    tabs = jigsaw_auto.assembly.tabPlane(cuts,cuts.shoulders);
    if ~isempty(tabs)
        selected = cuts.shoulders;
        tabs.foreground = cameraMask(selected);
        result = jigsaw_auto.assembly.levelPhoto(tabs);
        return
    end
end
rectangles = jigsaw_auto.assembly.rectanglePlane(cuts);
if ~isempty(rectangles)
    rectangles.foreground = cameraMask(cuts);
    result = jigsaw_auto.assembly.levelPhoto(rectangles);
    return
end
if isempty(rim) || numel(rim.masks)~=numel(cuts.masks)
    result = fitPlane(cuts,advance);
    if ~isempty(cuts.frame)
        result = optimizePhoto(result,advance);
    end
    return
end
[result,prior] = fitPlane(cuts,@(fraction) advance(fraction/2));
advance(.5);
[candidate,candidatePrior] = fitPlane(rim,@(fraction) advance(.5+fraction/2));
if numel(unique(candidate.groups))<=numel(unique(result.groups)) && ...
        evidence(candidate,false)+candidatePrior>evidence(result,false)+prior
    result = candidate;
    selected = rim;
end
result = optimizePhoto(result,advance);
end

function result = optimizePhoto(result,advance)
% Camera candidates use the bounded initial layout. Optimize the selected
% observed reconstruction once, preserving its camera and foreground.
n=numel(result.groups);
if n<3 || size(result.candidates,1)<=2*n*(n-1)
    return
end
advance(.98);
matchable = false(1,n);
for k=1:n
    matchable(k) = ~isempty(jigsaw_auto.assembly.connectedCut(result.masks{k}));
end
% Small collections can afford an independent search on the chosen
% plane. A long window anchors rotation, while shorter ones can stop at
% an unequal junction. Do not mix their rankings with free-scale fits.
small = n<16;
if small
    original = result.candidates;
    links = jigsaw_auto.assembly.fragmentCandidates(result.tiles,result.masks,1,matchable,[4 5 6 8]);
else
    links = result.candidates;
    if any(result.tilt)
        extra = jigsaw_auto.assembly.fragmentCandidates(result.tiles,result.masks,1,matchable,[3 8]);
        links = jigsaw_auto.assembly.mergeFragmentCandidates(links,extra,result.masks);
    end
    % A quarter perimeter covers a straight side on a roughly square cut.
    % Shorter arcs can stop before a junction on a torn or unequal neighbor.
    local = jigsaw_auto.assembly.fragmentCandidates(result.tiles,result.masks,1,matchable,[4 6 10],true);
    links = jigsaw_auto.assembly.mergeFragmentCandidates(links,local,result.masks);
end
candidate=jigsaw_auto.assembly.fragmentLayout(result.tiles,result.masks, ...
    links,result.required,result.blocked);
% Projected contours can corroborate a false seam by chance. Require at
% least the evidence of one ideal independent contact before changing the
% selected camera layout.
minimumGain = 1;
oldQuality = sum(1./(1+result.cost+result.residual));
newQuality = sum(1./(1+candidate.cost+candidate.residual));
% Additional windows can supply plausible competing edges. Accept their
% global placement only with evidence of an independent loop.
loop = size(candidate.pairs,1)>n-numel(unique(candidate.groups));
% More weak closures can inflate the sum while degrading the typical
% contact. Require nondecreasing evidence per accepted join as well.
preservesMean = newQuality*numel(result.cost)>=oldQuality*numel(candidate.cost);
if small
    % A local repair should retain a majority of the original neighbors.
    % Compare raw coverage even below the frame bonus threshold so a
    % folded chain cannot win merely by adding one inexpensive contact.
    kept = ismember(result.pairs,candidate.pairs,'rows');
    loop = loop && numel(candidate.cost)>numel(result.cost) && ...
        nnz(kept)>numel(kept)/2;
    if loop
        % Closing a previously open frame independently supports a turn
        % correction. Another open chain cannot provide that evidence.
        [before,wasFramed] = coverage(result);
        [after,framed] = coverage(candidate);
        loop = after>=before && ((framed && ~wasFramed) || stableTurns(result,candidate,kept));
    end
end
if preservesMean && newQuality>=oldQuality+minimumGain && ...
        numel(unique(candidate.groups))<=numel(unique(result.groups)) && loop
    candidate.tilt=result.tilt;
    candidate.foreground=result.foreground;
    result=jigsaw_auto.assembly.levelPhoto(candidate);
elseif ~small
    result.candidates = links;
end
% Fit only the selected plane. A nearly complete frame and a closed
% path provide independent support for a common pixel scale.
% Below a 32-pixel radius the four-pixel raster floor controls the
% contact tolerance. Larger faces already constrain scale from long arcs.
fine = small && median(sqrt(cellfun(@nnz,result.masks))/2)<=32;
if fine && all(result.groups==result.groups(1))
    refined = jigsaw_auto.assembly.fragmentLayout(result.tiles,result.masks, ...
        result.candidates,result.required,result.blocked,true,true);
    refined.tilt = result.tilt;
    refined.foreground = result.foreground;
    result = jigsaw_auto.assembly.levelPhoto(refined);
end
if fine
    % A rejected layout does not invalidate its local measurements.
    % Keep the chosen ordering first for subsequent manual constraints.
    local = jigsaw_auto.assembly.fragmentCandidates(result.tiles,result.masks,1,matchable,[4 6 8],true);
    rigid = jigsaw_auto.assembly.mergeFragmentCandidates(links,local,result.masks);
    [~,framed] = coverage(result);
    if ~framed && size(rigid,1)>size(links,1)
        alternative = jigsaw_auto.assembly.fragmentLayout(result.tiles,result.masks, ...
            sortrows(rigid,3),result.required,result.blocked,true,true);
        if all(alternative.groups==alternative.groups(1)) && ...
                size(alternative.pairs,1)>=n && coverage(alternative)>.8 && ...
                evidence(alternative,true)>evidence(result,true)
            alternative.tilt = result.tilt;
            alternative.foreground = result.foreground;
            result = jigsaw_auto.assembly.levelPhoto(alternative);
        end
    end
    result.candidates = jigsaw_auto.assembly.mergeFragmentCandidates( ...
        result.candidates,[original;rigid],result.masks);
end
advance(.99);
end

function [result,prior] = fitPlane(cuts,advance)
prior = 0;
images = cuts.images;
masks = cuts.masks;
origins = cuts.origins;
frame = cuts.frame;
if isempty(frame)
    result = jigsaw_auto.assembly.fragments(images,masks);
    result.tilt = [0 0];
    return
end
% A large photographed collection can contain a few damaged detections.
% They remain in the layout as isolated observed pieces, so one uncertain
% outline cannot prevent matching the other fragments.
preserveUnresolved = numel(masks)>=32;
matchable = true(size(masks));
if preserveUnresolved
    for k=1:numel(masks)
        matchable(k) = ~isempty(jigsaw_auto.assembly.connectedCut(masks{k}));
    end
    if nnz(matchable)<2
        error("jigsaw_auto:Mask","Fewer than two connected photographed outlines remain.");
    end
end
result = jigsaw_auto.assembly.fragments(images,masks,false,matchable,false);
result.tilt = [0 0];
foreground = cameraMask(cuts);
if numel(images)<3
    result.foreground = foreground;
    return
end
% Include oblique views from either side of a landscape or portrait frame.
directions = [0 1;0 -1;1 0;-1 0];
% Half and full steps up to a moderate oblique view. Steeper views
% magnify pixel uncertainty near the far edge of the photograph.
maxTilt = 35;
coarse = [0 0;round(maxTilt/2)*directions;maxTilt*directions];
trials = coarse;
[estimate,oblique] = jigsaw_auto.assembly.estimateTilt(masks(matchable),origins(matchable,:),frame);
native = result;
nativeScore = evidence(native,true);
best = nativeScore-cameraPenalty(native,[0 0],estimate,coarse);
supported = false;
if any(estimate)
    % Bracket corner localization error by two degrees on either side.
    around = estimate+[-2;0;2]*sign(estimate);
    trials = unique([trials;around(max(abs(around),[],2)<=40,:)],'rows','stable');
end
if any(oblique)
    trials = [trials;oblique];
    % Unequal cuts leave few usable corners. Check a local bracket
    % twice as wide as the corner bracket for a twofold span in
    % equivalent side lengths.
    areas = cellfun(@nnz,masks);
    if max(areas)>4*min(areas)
        nearby = oblique+4*directions;
        trials = [trials;nearby(sum(nearby.^2,2)<=40^2,:)];
    end
end
[trials,bonus] = jigsaw_auto.assembly.crowdCamera(masks(matchable),origins(matchable,:),frame,trials);
for k=1:size(trials,1)
    advance(k/(size(trials,1)+1));
    tilt = trials(k,:);
    if preserveUnresolved
        [tiles,parts,projected] = jigsaw_auto.assembly.rectifyCuts(images,masks,origins,frame,tilt,matchable);
    else
        [tiles,parts,projected] = jigsaw_auto.assembly.rectifyCuts(images,masks,origins,frame,tilt);
    end
    if isempty(parts)
        continue
    end
    candidate = jigsaw_auto.assembly.fragments(tiles,parts,true,projected,false);
    measured = evidence(candidate,true)+bonus(k);
    supported = supported || (measured>nativeScore && ...
        numel(unique(candidate.groups))<=numel(unique(native.groups)));
    value = measured-cameraPenalty(candidate,tilt,estimate,coarse);
    if value>best && numel(unique(candidate.groups))<=numel(unique(result.groups))
        result = candidate;
        result.tilt = tilt;
        best = value;
        prior = bonus(k);
    end
end
% An angle prior can rank competing projections, but cannot by itself
% justify resampling the native image.
if ~supported
    result = native;
    prior = 0;
end
result.foreground = foreground;
result = jigsaw_auto.assembly.levelPhoto(result);
end

function penalty = cameraPenalty(candidate,tilt,estimate,coarse)
penalty = 0;
n = numel(candidate.groups);
% Eight trees cover all single omissions only through eight pieces.
% Large collections have their own camera prior. In between, without
% a measured cycle, compare coarse angles only and discount projected
% shortening relative to the independent outline estimate.
if n>8 && n<16 && size(candidate.pairs,1)<n
    if ~ismember(tilt,coarse,'rows')
        penalty = inf;
        return
    end
    penalty = 1-cos(norm(tilt-estimate)*pi/180);
end
end

function value = evidence(r,requireLoop)
% A plane needs loop evidence. For comparing two outlines on the same
% input, use frame agreement even when a closure is missing.
value = sum(1./(1+r.cost+r.residual));
if all(r.groups==r.groups(1)) && (~requireLoop || size(r.pairs,1)>=numel(r.groups))
    [y,x] = find(jigsaw_auto.pixels.perimeter(r.labels>0));
    value = value+jigsaw_auto.assembly.frameSupport(complex(x,y),nnz(r.labels));
end
end

function ok = stableTurns(original,proposal,kept)
% Compare turns relative to the neighbor, independent of board rotation.
% Beyond half a quarter turn a shared pair suggests a different side.
change = proposal.rotation./original.rotation;
pairs = original.pairs(kept,:);
ok = all(real(change(pairs(:,1))./change(pairs(:,2)))>cos(pi/4));
end

function [fraction,framed] = coverage(r)
[y,x] = find(jigsaw_auto.pixels.perimeter(r.labels>0));
[support,~,fraction] = jigsaw_auto.assembly.frameSupport(complex(x,y),nnz(r.labels));
framed = support>0;
end

function foreground = cameraMask(cuts)
masks = cuts.masks;
origins = cuts.origins;
frame = cuts.frame;
% Keep the observed mask in camera coordinates, even after an edit or turn.
foreground = false(frame);
for k=1:numel(masks)
    [y,x] = find(masks{k});
    ids = sub2ind(frame,y+origins(k,3)-1,x+origins(k,2)-1);
    foreground(ids) = true;
end
end
