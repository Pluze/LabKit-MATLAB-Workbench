function [mask,region,paper,onMat] = fragmentMask(rgb)
% Recover shadow bridges only when a second segmentation independently
% isolates substantial bodies inside the same foreground.
% On a dark neutral desk, the light substrate of a printed page is
% stronger evidence than individual glyphs or reflected light on grain.
paper = false;
onMat = false;
gray = mean(single(rgb),3);
depth = min(8,size(gray,1));
border = gray([1:depth end-depth+1:end],:);
if median(border(:))<85 && nnz(gray>160)>.005*numel(gray)
    bright = gray>105;
    page = jigsaw_auto.pixels.fill(jigsaw_auto.pixels.closeMask(bright,ones(9)),'holes');
    page = jigsaw_auto.pixels.retain(page,128);
    bodies = jigsaw_auto.pixels.components(page);
    if bodies.NumObjects>=4 && nnz(page)<.5*numel(page) && ...
            nnz(max(rgb,[],3)-min(rgb,[],3)>24)<.01*nnz(page)
        % A wide closing can bridge adjacent shreds. Prefer a narrower
        % closing only when it separates substantial pieces rather than
        % individual glyphs.
        fine = jigsaw_auto.pixels.fill(jigsaw_auto.pixels.closeMask(bright,ones(5)),'holes');
        fine = jigsaw_auto.pixels.retain(fine,128);
        parts = jigsaw_auto.pixels.components(fine);
        areas = cellfun(@numel,parts.PixelIdxList);
        if parts.NumObjects>bodies.NumObjects && min(areas)>.4*median(areas)
            page = fine;
        end
        % A gray photograph can also have bright islands. Trust a
        % substrate only when it surrounds repeated ink marks, with
        % at least three times as much exposed paper as ink. Ignore
        % two pixels at a cut and marks no larger than a 2-by-2 speck.
        inside = jigsaw_auto.pixels.shrink(page,ones(5));
        ink = inside & ~bright;
        marks = jigsaw_auto.pixels.components(ink);
        marksPerBody = 8; % Two short rows of four separated strokes.
        paper = nnz(ink)*4<=nnz(inside) && ...
            nnz(cellfun(@numel,marks.PixelIdxList)>4)>=marksPerBody*max(bodies.NumObjects,parts.NumObjects);
        mask = page;
        region = page;
        return
    end
end
[mask,onMat] = jigsaw_auto.sourceFiles.tableMask(rgb);
if onMat
    region = mask;
    return
end
initial = jigsaw_auto.pixels.components(mask);
areas = cellfun(@numel,initial.PixelIdxList);
% A sparse field of small fragments on a dark mat can expose illumination
% bands that a broad tabletop median mistakes for additional pieces.
minimumCrowd = 32;
maximumFieldCoverage = .25;
darkRimLevel = 100;
rimLevel = median(border(:));
if initial.NumObjects>=minimumCrowd && nnz(mask)<maximumFieldCoverage*numel(mask) && ...
        rimLevel<darkRimLevel
    typical = sqrt(median(areas));
    candidate = localForeground(rgb,typical);
    local = jigsaw_auto.pixels.components(candidate);
    % Keep the alternate only when it independently identifies mainly
    % dark material, and agrees with at least half of the smaller mask.
    % Colorful fragments still use the original color model.
    minimumAgreement = .5;
    if local.NumObjects>=minimumCrowd && median(gray(candidate))<rimLevel && ...
            nnz(candidate & mask)>=minimumAgreement*min(nnz(candidate),nnz(mask))
        mask = candidate;
    end
end
region = mask;
cc = jigsaw_auto.pixels.components(mask);
sizes = cellfun(@numel,cc.PixelIdxList);
if isempty(sizes)
    return
end
% A pair joined at a tip can be only a third larger than a wide piece.
if max(sizes)>1.3*median(sizes)
    detail = jigsaw_auto.sourceFiles.detailMask(rgb);
    split = jigsaw_auto.pixels.components(detail);
    smaller = min(cellfun(@numel,split.PixelIdxList));
    if split.NumObjects>cc.NumObjects && smaller>.25*median(sizes) && ...
            nnz(mask & detail)>.80*max(nnz(mask),nnz(detail))
        mask = detail;
    end
end
% Find the transition between the printed face and the background along
% the inward normal. A fixed erosion loses dark print and retains shadows.
seed = mask;
smooth = jigsaw_auto.pixels.box(single(mask),15);
[dx,dy] = gradient(smooth);
band = find(smooth>.06 & smooth<.94 & hypot(dx,dy)>.03);
[h,w] = size(mask);
[y,x] = ind2sub(size(mask),band);
radius = 8;
step = radius./hypot(dx(band),dy(band));
u = round(dx(band).*step);
v = round(dy(band).*step);
inside = max(1,min(h,y+v))+h*(max(1,min(w,x+u))-1);
outside = max(1,min(h,y-v))+h*(max(1,min(w,x-u))-1);
colors = reshape(single(rgb),[],3);
a = colors(inside,:);
b = colors(outside,:);
contrast = sum((a-b).^2,2);
valid = mask(inside) & ~mask(outside) & contrast>30^2;
near = sum((colors(band,:)-b).*(a-b),2)>.5*contrast;
mask(band(valid)) = near(valid);
mask = jigsaw_auto.pixels.fill(jigsaw_auto.pixels.closeMask(mask,ones(3)),'holes');
% A color transition can detach a sliver of shadow. Retain small bodies
% already present in the seed, but do not promote new rim debris to pieces.
parts = jigsaw_auto.pixels.components(mask,4);
for k=1:parts.NumObjects
    ids = parts.PixelIdxList{k};
    if numel(ids)<64 || (numel(ids)<.05*median(sizes) && ~any(seed(ids) & smooth(ids)>.94))
        mask(ids) = false;
    end
end
% For a field of unequal cuts, guard against glare inside one small
% piece. Do not let texture join previously separate silhouettes.
if cc.NumObjects>8 && max(sizes)>1.3*median(sizes)
    recovered = enclosedPrint(gray,mask,median(sizes));
    if nnz(recovered)>nnz(mask)
        check = jigsaw_auto.pixels.components(recovered,4);
        if check.NumObjects==nnz(cellfun(@numel,parts.PixelIdxList)>=64)
            region = region | (recovered & ~mask);
            mask = recovered;
        end
    end
end
end

function recovered = enclosedPrint(gray,mask,typicalArea)
% Texture can remain visible where glare erased the color contrast.
% Bridge breaks only across the blur band, then discard that entire
% band before adding enclosed interiors back to their original pieces.
[gx,gy] = gradient(gray);
% Six levels in a byte image reject gradual illumination changes.
edges = jigsaw_auto.pixels.box(hypot(gx,gy),3)>6;
band = ones(7);
filled = jigsaw_auto.pixels.fill(jigsaw_auto.pixels.closeMask(edges,band),'holes');
cores = jigsaw_auto.pixels.components(jigsaw_auto.pixels.shrink(filled,band));
recovered = mask;
for k=1:cores.NumObjects
    ids = cores.PixelIdxList{k};
    % Require both an existing anchor and a substantial missing patch.
    % Avoid extending every outline by isolated edge pixels.
    if any(mask(ids)) && nnz(~mask(ids))>.05*typicalArea
        recovered(ids) = true;
    end
end
recovered = jigsaw_auto.pixels.fill(recovered,'holes');
end

function mask = localForeground(rgb,typical)
% Estimate the substrate just beyond a small fragment, avoiding the broad
% background estimate that misses lighting bands on a dark tabletop.
dims = size(rgb,[1 2]);
backgroundResolution = 384;
reduction = min(1,backgroundResolution/max(dims));
small = jigsaw_auto.pixels.resize(single(rgb),reduction,'bilinear');
% The median window spans more than three typical fragment widths.
span = max(7,2*ceil(1.8*typical*reduction)+1);
background = zeros(size(small),'single');
for c=1:3
    background(:,:,c) = jigsaw_auto.pixels.middle(small(:,:,c),[span span],'symmetric');
end
background = jigsaw_auto.pixels.resize(background,dims,'bilinear');
residual = single(rgb)-background;
residual = sqrt(sum(residual.^2,3));
% Require a visible color change and suppress isolated noise from grain.
residual = jigsaw_auto.pixels.box(residual,3);
rimContrast = 18;
mask = residual>rimContrast;
mask = jigsaw_auto.pixels.retain(jigsaw_auto.pixels.fill( ...
    jigsaw_auto.pixels.closeMask(jigsaw_auto.pixels.openMask(mask,ones(3)),ones(3)),'holes'),64);
% A weak isolated response to table grain is not sufficient evidence for
% another paper fragment. Preserve its lower-contrast rim when a material
% core independently supports the body.
parts = jigsaw_auto.pixels.components(mask);
coreContrast = 30;
minimumCoreFraction = .12;
for k=1:parts.NumObjects
    ids = parts.PixelIdxList{k};
    if nnz(residual(ids)>coreContrast)<max(6,minimumCoreFraction*numel(ids))
        mask(ids) = false;
    end
end
end
