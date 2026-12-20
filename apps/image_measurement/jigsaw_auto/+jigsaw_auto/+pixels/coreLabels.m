function labels = coreLabels(interior,minimumArea)
% Extend distinct substantial cores to their nearest surrounding pixels.
parts = jigsaw_auto.pixels.components(interior);
strong = find(cellfun(@numel,parts.PixelIdxList)>minimumArea);
labels = [];
if numel(strong)<2
    return
end
seed = zeros(size(interior));
for k=1:numel(strong)
    seed(parts.PixelIdxList{strong(k)}) = k;
end
[~,near] = jigsaw_auto.pixels.distance(seed>0);
labels = seed(near);
end
