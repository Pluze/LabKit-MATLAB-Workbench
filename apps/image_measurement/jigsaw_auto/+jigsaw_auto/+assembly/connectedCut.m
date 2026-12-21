function mask = connectedCut(mask)
% Rotated or reprojected mattes can shed diagonal tips. Retain one body
% only when isolated pixels account for at most one percent of the area.
regions = jigsaw_auto.pixels.components(mask,4);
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
