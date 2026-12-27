function mask = connectedCut(mask,paper)
% Keep a single connected face. An indexed paper tooth can meet the
% next scan line at a corner. Free curves need an edge-connected path.
connectivity = 4;
if nargin>1 && paper
    connectivity = 8;
end
regions = jigsaw_auto.pixels.components(mask,connectivity);
if regions.NumObjects==1
    return
end
[area,largest] = max(cellfun(@numel,regions.PixelIdxList));
if isempty(area) || area<64 || area<.99*nnz(mask)
    mask = [];
    return
end
mask(:) = false;
mask(regions.PixelIdxList{largest}) = true;
end
