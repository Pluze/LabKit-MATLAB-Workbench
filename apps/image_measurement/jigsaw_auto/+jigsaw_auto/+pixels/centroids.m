function stats=centroids(cc,~)
stats=struct('Centroid',cell(cc.NumObjects,1));
for k=1:cc.NumObjects
    [y,x]=ind2sub(cc.ImageSize,cc.PixelIdxList{k});
    stats(k).Centroid=[mean(x) mean(y)];
end
end
