function [images,masks]=fragments(paths)
% Accept alpha cutouts or separated pieces on a contrasting substrate.
images=cell(1,numel(paths));masks=images;
for k=1:numel(paths)
    file=paths(k);
    [rgb,map,alpha]=imread(file);
    if ~isempty(map),rgb=ind2rgb(rgb,map);end
    if ismatrix(rgb),rgb=repmat(rgb,1,1,3);end
    if isempty(alpha)
        mask=jigsaw_auto.sourceFiles.tableMask(jigsaw_auto.pixels.bytes(rgb));
    else
        mask=alpha>0;
    end
    cc=jigsaw_auto.pixels.components(mask);
    pieces=cell(1,cc.NumObjects);parts=pieces;
    for i=1:cc.NumObjects
        ids=cc.PixelIdxList{i};
        if numel(ids)<64,continue,end
        [y,x]=ind2sub(size(mask),ids);
        rows=min(y):max(y);cols=min(x):max(x);
        part=false(numel(rows),numel(cols));
        part(sub2ind(size(part),y-min(y)+1,x-min(x)+1))=true;
        pieces{i}=rgb(rows,cols,:);
        parts{i}=part;
    end
    images{k}=pieces(~cellfun(@isempty,pieces));
    masks{k}=parts(~cellfun(@isempty,parts));
end
images=[images{:}];masks=[masks{:}];
end
