function mask = detailMask(image)
% Recover low-contrast artwork by its fine texture and visible cut boundary.
% Split a two-material surface only at a step common to both margins.
width = size(image,2);
margin = image([1:8 end-7:end],:,:);
step = abs(diff(single(margin),1,2));
[jump,column] = max(max(median(step,1),[],3));
if width>=200 && jump>45 && column>.12*width && column<.88*width
    left = jigsaw_auto.sourceFiles.detailMask(image(:,1:column,:));
    right = jigsaw_auto.sourceFiles.detailMask(image(:,column+1:end,:));
    mask = [left right];
    return
end

% Wood grain and lighting tend to vary over a broader area than a cut.
% Estimate the high frequency noise floor at the frame, excluding its rim.
gray = mean(single(image),3);
contrast = abs(gray-jigsaw_auto.pixels.box(gray,5));
detail = jigsaw_auto.pixels.box(contrast,3);
border = detail([2:12 end-11:end-1],:);
quantizationFloor = 1.1;
cutoff = max(quantizationFloor,jigsaw_auto.assembly.qtl(border,.9995));

% Whiten correlated background channels. Allow sensor quantization and
% require a strong color outlier before filling a weakly textured interior.
samples = double(reshape(image([1:12 end-11:end],:,:),[],3));
factor = chol(cov(samples)+1.5*eye(3));
pixels = reshape(single(image),[],3);
offset = (pixels-single(mean(samples)))/single(factor);
distance = reshape(sum(offset.^2,2),size(gray));
colorOutlier = 22;
paint = jigsaw_auto.pixels.openMask(distance>colorOutlier,ones(3));
boundary = jigsaw_auto.pixels.closeMask(paint | detail>cutoff,ones(5));
filled = jigsaw_auto.pixels.fill(boundary,'holes');
mask = jigsaw_auto.pixels.retain(jigsaw_auto.pixels.openMask(filled,ones(5)),256);
mask = separateCores(mask);
end

function mask = separateCores(mask)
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
% A single tab can add area but cannot enclose a core one fifth of a
% pitch from the boundary. Ignore cores smaller than a quarter pitch square.
for i=find(areas>1.25*area)
    [y,x] = ind2sub(size(mask),regions.PixelIdxList{i});
    rows = min(y):max(y);
    cols = min(x):max(x);
    part = false(numel(rows)+2,numel(cols)+2);
    part(sub2ind(size(part),y-min(y)+2,x-min(x)+2)) = true;
    depth = jigsaw_auto.pixels.distance(~part);
    labels = jigsaw_auto.pixels.coreLabels(depth>.20*sqrt(area),.06*area);
    if isempty(labels)
        continue
    end
    % Remove only the shared boundary so the area fit sees separate cuts.
    boundary = jigsaw_auto.pixels.expand(labels,ones(3))~=jigsaw_auto.pixels.shrink(labels,ones(3));
    erase = boundary & part;
    mask(rows,cols) = mask(rows,cols) & ~erase(2:end-1,2:end-1);
end
end
