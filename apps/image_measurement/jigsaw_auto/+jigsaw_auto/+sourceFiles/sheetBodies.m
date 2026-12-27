function [image,sheet] = sheetBodies(path,progress,advance,reference,policy)
% A tabletop may contain several materials and an exposed camera frame.
% A uniform scan has one background model, estimated from the margins.
sheet = [];
image = jigsaw_auto.pixels.bytes(imread(path));
dims = size(image,[1 2]);
if min(dims)<3 || size(image,3)~=3
    return
end
margins = single(image([1:3 end-2:end],:,:));
bg = median(reshape(margins,[],3),1);
paper = min(bg)>=190 && min(dims)>=512 && std(margins(:,:,2),0,'all')>6;
grain = min(dims)>=128 && min(bg)<190 && ...
    (max(bg)-min(bg)>6 || std(single(jigsaw_auto.pixels.luminance(image(1,:,:))))>25);
table = grain || paper || jigsaw_auto.sourceFiles.hasMat(image);
% Preserve the small-picture workflow when there are too few isolated
% observations for a common pitch. A scan needs a larger sample because
% it lacks the independent colour and texture masks of a photograph.
if table
    [mask,onMat,subtle,housing] = jigsaw_auto.sourceFiles.tableMask(image);
    minimumPieces = 8;
    scan = struct('mask',mask,'bg',bg,'noise',0,'level',24,'varying',true);
else
    [image,scan] = jigsaw_auto.sourceFiles.scanMask(image,bg);
    if scan.varying && scan.noise>14
        return
    end
    minimumPieces = 80;
end

regions = jigsaw_auto.pixels.components(scan.mask);
areas = cellfun(@numel,regions.PixelIdxList);
% Ignore components below a 16-pixel pitch when estimating body size.
initial = areas(areas>=256);
if ~table && numel(initial)<minimumPieces
    return
end
area = median(initial);
if table
    coarse = areas>.54*area & areas<1.68*area;
    % Dense, well-separated sheets already account for the ink. Avoid
    % quadratic association of all masks unless explicitly requested.
    dense = nnz(coarse)>256 && sum(areas(coarse))>=.85*nnz(scan.mask);
    joint = isempty(reference) && (strcmpi(policy,'deep') || (~dense && strcmpi(policy,'auto')));
    if joint
        sheet = jigsaw_auto.sourceFiles.photographBodies(image,mask,onMat,subtle,progress,advance);
        if ~isempty(sheet)
            % A marking on the frame cannot be a separate puzzle piece.
            sheet.housing = housing;
            sheet = describe(sheet,cellfun(@numel,sheet.parts),scan,true,true);
        end
        return
    end
    if numel(initial)<5
        return
    end
    [regions,areas] = jigsaw_auto.assembly.splitGroups(regions,areas,area,dims);
end
% A tab or a partial shadow can move a body outside the nominal area.
% Allow extra variation on a tabletop and compare oversized scan
% components to the local pitch before attempting any mask expansion.
keep = find(areas>.54*area & areas<(1.48+.2*table)*area);
if scan.varying && scan.level<24 && numel(keep)>=32
    extras = perspectiveNeighbors(regions,areas,area,keep,dims);
    keep = [keep extras];
end
parts = regions.PixelIdxList(keep);
mask = scan.mask;
if any(areas>.08*area & areas<=.54*area)
    [parts,mask] = recoverInk(image,scan,parts,area,areas);
end
if scan.varying && ~isempty(parts)
    parts = mergeSmall(parts,dims,area);
end
if numel(parts)<minimumPieces || sum(cellfun(@numel,parts))<.85*nnz(mask)
    return
end
group = struct('parts',{parts},'cluster',zeros(1,numel(parts)),'mask',mask,'residual',[],'housing',[]);
sheet = describe(group,initial,scan,table,false);
end

function sheet = describe(sheet,initial,scan,table,estimated)
sheet.initialAreas = initial;
sheet.estimated = estimated;
sheet.table = table;
sheet.bg = scan.bg;
sheet.varying = scan.varying;
sheet.level = scan.level;
sheet.noise = scan.noise;
end

function extra = perspectiveNeighbors(regions,areas,area,keep,dims)
% A moving median over the 32 closest pieces measures the magnification.
oversized = find(areas>=1.48*area & areas<2*area);
centers = componentCenters(regions.PixelIdxList(keep),dims);
accept = false(size(areas));
for k=oversized
    pixels = regions.PixelIdxList{k};
    [y,x] = ind2sub(dims,pixels);
    [~,order] = mink(sum((centers-[mean(y) mean(x)]).^2,2),32);
    local = median(areas(keep(order)));
    accept(k) = areas(k)<1.48*local && fitsPiece(pixels,dims,local);
end
extra = find(accept);
end

function [parts,mask] = recoverInk(image,scan,parts,area,areas)
% Preserve reliable boundaries. A newly detected region must be
% disjoint from every accepted piece, including earlier recoveries.
mask = scan.mask;
known = false(size(mask));
for k=1:numel(parts)
    known(parts{k}) = true;
end
if scan.level<24 && 5*scan.noise<scan.level
    threshold = max(3+3*scan.varying,(3+2*scan.varying)*scan.noise);
    faint = scan.delta>max(threshold,scan.contrast);
    extra = jigsaw_auto.pixels.components(jigsaw_auto.assembly.fillSheet( ...
        jigsaw_auto.pixels.closeMask(faint,ones(3))));
    [parts,known] = addIsolated(parts,known,extra.PixelIdxList,area,false);
    mask = mask | known;
end
if isempty(parts) || ~any(areas>.15*area & areas<=.54*area)
    return
end
% Link fragments only outside a tenth-pitch guard around good pieces.
radius = max(1,round(.10*sqrt(area)));
kernel = ones(2*radius+1);
isolated = mask;
range = max(scan.bg)-min(scan.bg);
if scan.varying && range<8
    chroma = max(image,[],3)-min(image,[],3);
    cutoff = max(5,range+3*scan.noise);
    isolated = isolated | (chroma>cutoff & jigsaw_auto.pixels.expand(mask,kernel));
end
isolated = isolated & ~jigsaw_auto.pixels.expand(known,kernel);
closed = jigsaw_auto.pixels.closeMask(isolated,kernel);
blobs = jigsaw_auto.pixels.components(jigsaw_auto.assembly.fillSheet(closed));
[parts,known] = addIsolated(parts,known,blobs.PixelIdxList,area,true);
mask = mask | known;
if ~scan.varying || scan.level>=24
    return
end
% Expand small traces locally. Refresh centers after each accepted fit
% so two fragments cannot claim the same support independently.
count = numel(parts);
parts = [parts cell(1,blobs.NumObjects)];
centers = [componentCenters(parts(1:count),size(mask));zeros(blobs.NumObjects,2)];
for k=1:blobs.NumObjects
    seed = blobs.PixelIdxList{k};
    seed = seed(mask(seed));
    if numel(seed)<=.05*area || numel(seed)>.54*area || any(known(seed))
        continue
    end
    [pixels,center] = fitTrace(seed,scan,area,known,parts,centers(1:count,:),radius);
    if ~isempty(pixels)
        count = count+1;
        parts{count} = pixels;
        centers(count,:) = center;
        mask(pixels) = true;
        known(pixels) = true;
    end
end
parts = parts(1:count);
end

function [parts,known] = addIsolated(parts,known,candidates,area,closed)
% Closed bridges can merge several traces, so require a plausible
% outline as well as the area of one body.
sizes = cellfun(@numel,candidates);
accept = sizes>.40*area & sizes<1.48*area;
if closed
    accept = sizes>=.40*area & sizes<=1.48*area;
end
for k=find(accept)
    pixels = candidates{k};
    accept(k) = ~any(known(pixels)) && (~closed || fitsPiece(pixels,size(known),area));
    if accept(k)
        known(pixels) = true;
    end
end
parts = [parts candidates(accept)];
end

function [pixels,center] = fitTrace(seed,scan,area,known,parts,centers,radius)
pixels = [];
center = [];
dims = size(known);
[y,x] = ind2sub(dims,seed);
near = any(sum((centers-[mean(y) mean(x)]).^2,2)<area);
if near && numel(seed)<=.15*area
    return
end
span = ceil(sqrt(area));
rows = max(1,round(mean(y))-span):min(dims(1),round(mean(y))+span);
cols = max(1,round(mean(x))-span):min(dims(2),round(mean(x))+span);
rr = max(1,rows(1)-radius):min(dims(1),rows(end)+radius);
cc = max(1,cols(1)-radius):min(dims(2),cols(end)+radius);
blocked = jigsaw_auto.pixels.expand(known(rr,cc),ones(2*radius+1));
allowed = ~blocked(rows-rr(1)+1,cols-cc(1)+1);
patch = scan.delta(rows,cols);
% Only isolated traces can borrow blurred or bridged pixels. Near a
% neighbor the original contrast must explain the entire footprint.
minimumFraction = .54;
passes = 1+(~near)*(1+(radius>1));
for pass=1:passes
    if pass==2
        patch = conv2(patch,ones(3)/9,'same');
        minimumFraction = .40;
    end
    mask = patch>max(4,4*scan.noise) & allowed;
    if pass==3
        mask = jigsaw_auto.pixels.closeMask(mask,ones(2*radius+1));
    end
    filled = jigsaw_auto.pixels.fill(jigsaw_auto.pixels.closeMask(mask,ones(3)),'holes');
    components = jigsaw_auto.pixels.components(filled);
    for j=1:components.NumObjects
        local = components.PixelIdxList{j};
        if numel(local)<minimumFraction*area || numel(local)>1.48*area || ...
                ~fitsPiece(local,size(filled),area)
            continue
        end
        [row,col] = ind2sub(size(filled),local);
        candidate = reshape(sub2ind(dims,rows(row),cols(col)),[],1);
        if any(known(candidate)) || nnz(ismember(seed,candidate))<.8*numel(seed)
            continue
        end
        mid = [mean(rows(row)) mean(cols(col))];
        neighbors = find(sum((centers-mid).^2,2)<area);
        if ~isempty(neighbors)
            if pass>1 || numel(neighbors)>1 || numel(local)>=area
                continue
            end
            other = parts{neighbors};
            if numel(other)>=area || numel(other)+numel(local)>1.48*area || ...
                    ~fitsPiece([other;candidate],dims,area)
                continue
            end
        elseif near
            continue
        end
        pixels = candidate;
        center = mid;
        return
    end
end
end

function parts = mergeSmall(parts,dims,area)
% Two undersized detections can be one piece only when their joint
% extent and combined area fit the same footprint as an isolated body.
sizes = cellfun(@numel,parts);
small = find(sizes<area);
centers = componentCenters(parts(small),dims);
[~,order] = sort(centers(:,1));
centers = centers(order,:);
small = small(order);
taken = false(size(parts));
for j=1:numel(small)
    a = small(j);
    if taken(a)
        continue
    end
    for k=j+1:numel(small)
        if centers(k,1)-centers(j,1)>sqrt(area)
            break
        end
        b = small(k);
        if taken(b) || sizes(a)+sizes(b)>1.48*area || sum((centers(j,:)-centers(k,:)).^2)>area
            continue
        end
        pixels = [parts{a};parts{b}];
        if fitsPiece(pixels,dims,area)
            parts{a} = pixels;
            taken(b) = true;
            break
        end
    end
end
parts = parts(~taken);
end

function centers = componentCenters(parts,dims)
centers = zeros(numel(parts),2);
for k=1:numel(parts)
    [row,col] = ind2sub(dims,parts{k});
    centers(k,:) = [mean(row) mean(col)];
end
end

function ok = fitsPiece(pixels,dims,area)
% A rotated square with a tab at each end fits inside this diameter.
[row,col] = ind2sub(dims,pixels);
ok = max(max(row)-min(row),max(col)-min(col))<=1.9*sqrt(area);
end
