function mask = separateCores(mask,seed)
% A shadow can bridge adjacent pieces. Estimate typical size by foreground
% mass so that numerous tiny specks cannot set the erosion radius.
regions = jigsaw_auto.pixels.components(mask);
areas = sort(cellfun(@numel,regions.PixelIdxList));
if isempty(areas)
    return
end
typical = areas(find(cumsum(areas)>=sum(areas)/2,1));
% Keep distant pieces down to roughly half the nominal linear scale.
mask = jigsaw_auto.pixels.retain(mask,.22*typical);
regions = jigsaw_auto.pixels.components(mask);
areas = cellfun(@numel,regions.PixelIdxList);
area = median(areas);
% Two touching tabs can enclose a strip of table. Measure thickness
% before filling that gap. A body has a core at least a quarter
% pitch square, one fifth of a pitch from the outer contour. When
% internal voids are also measured, allow a smaller inscribed disk.
for i=find(areas>1.25*area)
    [y,x] = ind2sub(size(mask),regions.PixelIdxList{i});
    rows = min(y):max(y);
    cols = min(x):max(x);
    part = false(numel(rows)+2,numel(cols)+2);
    part(sub2ind(size(part),y-min(y)+2,x-min(x)+2)) = true;
    observed = part;
    observed(2:end-1,2:end-1) = observed(2:end-1,2:end-1) & seed(rows,cols);
    depth = jigsaw_auto.pixels.distance(~observed);
    radius = sqrt(area)/5;
    if any(part(:) & ~observed(:))
        radius = sqrt(area)/6;
    end
    labels = jigsaw_auto.pixels.coreLabels(depth>radius,.06*area);
    if isempty(labels)
        continue
    end
    % A long preassembled strip can have several narrow waists. A
    % partition must explain the area of every resulting piece.
    assigned = accumarray(labels(part),1);
    if any(assigned<.45*area | assigned>1.75*area)
        continue
    end
    % Remove only the shared boundary so the area fit sees separate cuts.
    boundary = jigsaw_auto.pixels.expand(labels,ones(3))~=jigsaw_auto.pixels.shrink(labels,ones(3));
    erase = boundary & part;
    mask(rows,cols) = mask(rows,cols) & ~erase(2:end-1,2:end-1);
end
mask = jigsaw_auto.pixels.retain(mask,.22*typical);
end
