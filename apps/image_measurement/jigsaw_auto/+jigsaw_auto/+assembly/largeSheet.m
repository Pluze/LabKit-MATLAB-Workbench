function result = largeSheet(path,progress,advance,live,reference,policy)
% Keep sensor coordinates throughout detection and measurement. The
% working pitch controls the sampling lattice only.
[image,sheet] = jigsaw_auto.sourceFiles.sheetBodies(path,progress,advance,reference,policy);
result = [];
if isempty(sheet)
    return
end
if sheet.estimated
    report = advance;
    advance = @(fraction) report(.2+.8*fraction);
end
if ~isempty(live)
    live('Detected foreground',sheet.mask);
end
count = numel(sheet.parts);
progress(sprintf('Rectifying %d separated pieces',count));
advance(.12);
areas = cellfun(@numel,sheet.parts);
pitch = sqrt(mean(areas));
% Snap a nearly integral pitch so that an exact scan remains lossless.
if abs(pitch-round(pitch))<.15
    pitch = round(pitch);
end
[plan,policy] = samplingPlan(sheet,pitch,reference,policy);
geometry = jigsaw_auto.geometry.sheetGeometry(sheet,pitch,plan.tabbed);
if plan.tabbed
    progress('Fitting opposite shoulders to the photograph');
    anchors = geometry.centers(:,1:2);
    [centers,axes,geometry.scale] = jigsaw_auto.geometry.opticalFrame(image,sheet,geometry,pitch);
    [centers,axes,geometry.inkShift] = jigsaw_auto.geometry.printPlane( ...
        image,centers,axes,geometry.scale,pitch);
    % Fit preassembled groups before completing a clipped silhouette.
    % A connected cell may have no visible shoulder on three sides.
    [geometry.centers,geometry.transforms,geometry.contacts] = ...
        jigsaw_auto.geometry.alignGroups(centers,axes,pitch*geometry.scale,anchors,sheet.cluster);
    for k=1:numel(geometry.scale)
        basis = geometry.transforms(:,:,k)*(pitch*geometry.scale(k));
        center = geometry.centers(k,1:2);
        pixels = [];
        if k<=count
            if hasInterior(geometry.crops{k},center-geometry.origins(k,:),basis)
                continue
            end
            pixels = sheet.parts{k};
        end
        [crop,origin,observed] = patchInterior(center,basis,size(sheet.mask),pixels);
        geometry.crops{k} = crop;
        geometry.origins(k,:) = origin;
        sheet.mask(observed) = true;
        areas(k) = nnz(crop);
    end
    count = numel(geometry.scale);
elseif plan.alpha
    geometry.alpha = jigsaw_auto.sourceFiles.edgeCoverage(image,sheet.bg,sheet.level);
end
retain = ~isempty(live) || (sheet.table && count<=256 && isempty(reference));
errors = [];
for pass=1:numel(plan.pitches)
    hint = [];
    if pass>1
        if plan.feedback
            if ~isfinite(result.residual)
                break
            end
            progress('Refitting disputed edges against the common plane');
            geometry = refit(geometry,errors);
        else
            if plan.adaptive && (~isstruct(result.review) || result.review.conflicts==0 || ...
                    result.support>=2*count-sum(size(result.layout)))
                break
            end
            progress('Rechecking disputed seams at higher resolution');
            hint = result.measuredFrame;
        end
    end
    [tiles,masks,profiles] = rectify(image,geometry,plan,pass,errors,live,advance);
    if plan.tabbed
        progress('Comparing frame sizes and missing pieces');
        candidate = assembleTable(image,geometry,pitch,tiles,masks,profiles,live);
    elseif isempty(reference)
        progress('Checking seam loops and rebuilding groups');
        candidate = jigsaw_auto.assembly.solvePieces(tiles,masks,[],[],live,policy,profiles,false,hint);
    else
        progress('Registering pieces against reference');
        candidate = jigsaw_auto.assembly.solvePieces(tiles,masks,[],reference,live);
    end
    if plan.feedback
        [candidate,errors] = checkSeams(candidate,tiles,profiles,pass);
        if pass>1 && candidate.residual>=result.residual
            break
        end
    elseif pass>1 && ~betterSupport(candidate,result)
        break
    end
    if pass>1
        candidate.coarsePitch = result.workingPitch;
        candidate.coarseSupport = result.support;
    end
    [candidate.image,candidate.labels] = jigsaw_auto.reconstruction.composeLayout( ...
        candidate.layout,tiles,masks,live);
    % A low seam residual can hide clipping under perspective. Measure
    % the retained area independently of the accepted contact scores.
    working = plan.pitches(pass);
    candidate.missingArea = 0;
    if geometry.projected
        coverage = cellfun(@nnz,masks)/working^2;
        candidate.missingArea = max(0,1-min(coverage)/median(coverage));
    end
    candidate.centers = geometry.centers;
    candidate.nativePitch = pitch;
    candidate.workingPitch = working;
    if retain
        measured = geometry.transforms.*reshape(geometry.scale*pitch/working,1,1,[]);
        candidate.inspection = struct('tiles',{tiles},'masks',{masks},'transform',measured, ...
            'initialAreas',sheet.initialAreas,'keptAreas',areas,'table',sheet.table,'noise',sheet.noise, ...
            'pass',pass,'feedback',plan.feedback,'soft',single(profiles),'varying',sheet.varying);
        if plan.feedback && pass>1
            candidate.inspection.previousResidual = result.residual;
        end
    end
    candidate.mode = 'Single sheet';
    if ~isempty(reference)
        candidate.mode = candidate.referenceInfo.message;
    end
    result = candidate;
    if ~plan.feedback && ~isfield(result,'closedSquares')
        break
    end
end
advance(.94);
result.preview = jigsaw_auto.pixels.resize(sheet.mask,min(1,1200/max(size(sheet.mask))),'nearest');
end

function ok = hasInterior(mask,center,basis)
% A light print can disappear along with the table. Check the inner
% half and the four corners separately from the possible sockets.
% On a 16-sample pitch leave one sample of optical uncertainty at
% each shoulder. A missing fifth of this core exceeds a whole tab.
[x,y] = meshgrid(-7:7);
core = max(abs(x),abs(y))<=4 | min(abs(x),abs(y))>=4;
points = basis*[x(core).';y(core).']/16+center.';
coverage = interp2(single(mask),points(1,:),points(2,:),'nearest',0);
ok = mean(coverage)>=.8;
end

function [mask,origin,pixels] = patchInterior(center,axes,dims,observed)
% A provisional interior bounded by the four measured shoulders.
% Leave room for the optical contour on all sides.
radius = ceil(.75*sum(abs(axes),2).');
origin = max([0 0],floor(center)-radius-1);
stop = min(fliplr(dims),ceil(center)+radius);
[x,y] = meshgrid(origin(1)+1:stop(1),origin(2)+1:stop(2));
local = axes\[x(:).'-center(1);y(:).'-center(2)];
inside = max(abs(local),[],1)<=.5;
if ~isempty(observed)
    % Keep observed tabs and avoid filling the mouths of sockets.
    inside = inside & (min(abs(local),[],1)>.18 | max(abs(local),[],1)<.36);
    [row,col] = ind2sub(dims,observed);
    row = row-origin(2);
    col = col-origin(1);
    keep = row>=1 & col>=1 & row<=size(x,1) & col<=size(x,2);
    inside(sub2ind(size(x),row(keep),col(keep))) = true;
end
mask = reshape(inside,size(x));
pixels = sub2ind(dims,y(mask),x(mask));
end

function [plan,policy] = samplingPlan(sheet,pitch,reference,policy)
compare = strcmpi(policy,'multiscale');
if compare || strcmpi(policy,'deep')
    policy = 'auto';
end
% Aim for eight million body pixels, with enough samples for each tab.
count = numel(sheet.parts);
cap = max(48,min(80,4*floor(sqrt(8e6/count)/4)));
working = max(16,min(cap,4*round(pitch/4)));
auto = isempty(reference) && strcmpi(policy,'auto');
% Joint pose search needs at least 24 samples across the body, and
% uses a square matrix of four directed observations per piece.
tabbed = sheet.table && count>=8 && count<=256 && working>=24 && auto;
feedback = ~tabbed && sheet.estimated && count<=1200 && count>=8;
adaptive = ~compare && auto && 2*working<=cap;
pitches = working;
% Automatic resampling needs a full octave. Explicit multiscale mode
% can use a fractional octave. Feedback changes the axes, not the pitch.
if feedback
    pitches = [working working];
elseif (compare || adaptive) && isempty(reference) && count>=2048 && working<cap
    pitches = [working min(2*working,cap)];
end
plan = struct('pitch',pitch,'pitches',pitches,'tabbed',tabbed,'feedback',feedback, ...
    'adaptive',adaptive,'profiles',isempty(reference) && (tabbed || sheet.varying), ...
    'reference',~isempty(reference),'alpha',~sheet.table && count>=2048 && auto);
end

function face = boundaryCoverage(mask,origin,alpha)
% Correct only the contour measurement, leaving the raster untouched.
count = conv2(double(mask),ones(3),'same');
rim = count>0 & count<9;
values = alpha(origin(2)+(1:size(mask,1)),origin(1)+(1:size(mask,2)));
face = double(mask);
face(rim) = double(values(rim))/255;
end

function geometry = refit(geometry,errors)
field = jigsaw_auto.geometry.planeFit(geometry.centers,geometry.transforms,geometry.scale,errors);
% An above-median residual gets the full correction. Leave strong
% observations close to their directly measured axes.
weights = min(1,errors(:)/max(.01,median(errors)));
axes = geometry.transforms;
axes = axes+reshape(weights,1,1,[]).*(field-axes);
geometry.transforms = axes;
geometry.centers(:,3) = reshape(atan2(axes(2,1,:),axes(1,1,:)),[],1);
end

function [tiles,masks,profiles] = rectify(image,geometry,plan,pass,errors,live,advance)
count = size(geometry.centers,1);
pitch = plan.pitches(pass);
[gridX,gridY] = meshgrid(((1:2*pitch)-pitch-.5)*plan.pitch/pitch);
tiles = cell(count,1);
masks = cell(count,1);
profiles = nan(4*count,pitch);
refine = plan.feedback && pass>1;
for k=1:count
    origin = geometry.origins(k,:);
    face = geometry.crops{k};
    axes = geometry.transforms(:,:,k);
    center = geometry.centers(k,:);
    x = center(1)+geometry.scale(k)*(gridX*axes(1,1)+gridY*axes(1,2));
    y = center(2)+geometry.scale(k)*(gridX*axes(2,1)+gridY*axes(2,2));
    if plan.tabbed || refine
        patch = image(origin(2)+(1:size(face,1)),origin(1)+(1:size(face,2)),:);
        if plan.tabbed
            face = jigsaw_auto.geometry.outlineCoverage(patch,face,geometry.inkShift);
        elseif errors(k)>=median(errors)
            face = jigsaw_auto.geometry.refineFace(patch,face);
        end
        [tiles{k},masks{k}] = opticalTile(patch,face,x-origin(1),y-origin(2));
    else
        [tiles{k},masks{k}] = scanTile(image,face,origin,round(x),round(y));
    end
    if plan.profiles || (~plan.reference && center(3)~=0)
        if plan.alpha
            face = boundaryCoverage(face,origin,geometry.alpha);
        end
        profiles(4*k-3:4*k,:) = jigsaw_auto.geometry.softContour( ...
            face,x-origin(1),y-origin(2),pass>1);
    end
    if mod(k,32)==0
        if ~isempty(live)
            live('Rectifying pieces',tiles(k-31:k));
        end
        advance(.12+(.82*(pass-1)+.5*k/count)/numel(plan.pitches));
    end
end
advance(.12+(.82*(pass-1)+.53)/numel(plan.pitches));
end

function [tile,mask] = opticalTile(patch,face,x,y)
mask = interp2(double(face),x,y,'linear',0)>=.5;
tile = zeros([size(x) 3],'uint8');
for channel=1:3
    ink = interp2(single(patch(:,:,channel)),x,y,'linear',255);
    ink(~mask) = 255;
    tile(:,:,channel) = uint8(ink);
end
end

function [tile,mask] = scanTile(image,face,origin,x,y)
% Reuse the in-mask indices for every channel of an exact raster.
inside = x>origin(1) & y>origin(2) & x<=origin(1)+size(face,2) & y<=origin(2)+size(face,1);
pixels = find(inside);
indices = y(pixels)-origin(2)+(x(pixels)-origin(1)-1)*size(face,1);
pixels = pixels(face(indices));
mask = false(size(x));
mask(pixels) = true;
tile = 255*ones([size(x) 3],'uint8');
source = y(pixels)+(x(pixels)-1)*size(image,1);
for channel=0:2
    tile(pixels+channel*numel(mask)) = image(source+channel*size(image,1)*size(image,2));
end
end

function output = assembleTable(image,geometry,pitch,tiles,masks,profiles,live)
span = pitch*geometry.scale;
observation = jigsaw_auto.matching.edgeDirections(image,geometry.centers,geometry.transforms,span,masks);
% Apply the exposure estimate only to the matching copy. The board and
% the inspection tiles retain the colour measured in the photograph.
gain = jigsaw_auto.matching.printGain(image,geometry.centers,geometry.transforms,span);
for k=1:numel(tiles)
    tiles{k} = uint8(double(tiles{k})/gain(k));
end
[output.layout,output.frameSupport,output.contactCost,output.rimCost] = ...
    jigsaw_auto.assembly.fitFrame(tiles,masks,profiles,[],1400,geometry.contacts,observation);
output.support = output.frameSupport;
output.residual = jigsaw_auto.matching.seamResidual(output.layout,profiles,tiles);
if ~isempty(live)
    [output.localCosts,output.localEdges] = mink(output.contactCost,8,2);
    output.evidence.partner = output.localEdges(:,1);
    live('Edge match margins',reshape(output.localCosts(:,2)-output.localCosts(:,1),4,[]));
end
end

function [result,errors] = checkSeams(result,tiles,profiles,pass)
[result.residual,errors] = jigsaw_auto.matching.seamResidual(result.layout,profiles,tiles);
result.bandMoves = 0;
if numel(tiles)>256 && isfinite(result.residual)
    model = jigsaw_auto.matching.contactModel(tiles,profiles);
    cost = jigsaw_auto.matching.stripCost(tiles,profiles,model);
    [candidate,moves] = jigsaw_auto.assembly.stripReview(result.layout,cost);
    if moves
        [residual,local] = jigsaw_auto.matching.seamResidual(candidate,profiles,tiles);
        if residual<result.residual
            result.layout = candidate;
            result.residual = residual;
            errors = local;
            result.bandMoves = moves;
        end
    end
end
result.refinementPass = pass;
end

function better = betterSupport(candidate,previous)
% Break a closed-square tie only with stronger support and a larger group.
better = isfield(candidate,'closedSquares') && candidate.support>previous.support && ...
    (candidate.closedSquares>previous.closedSquares || ...
    (candidate.closedSquares==previous.closedSquares && candidate.groups(1)>previous.groups(1)));
end
