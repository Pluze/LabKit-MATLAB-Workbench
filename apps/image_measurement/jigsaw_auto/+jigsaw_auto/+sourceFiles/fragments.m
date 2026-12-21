function [images,masks,origins,frame]=fragments(paths)
% Accept alpha cutouts or separated pieces on a contrasting substrate.
images=cell(1,numel(paths));masks=images;
frame=[];
origins=cell(numel(paths),1);
for k=1:numel(paths)
    file=paths(k);
    [rgb,map,alpha]=imread(file);
    if ~isempty(map),rgb=ind2rgb(rgb,map);end
    if ismatrix(rgb),rgb=repmat(rgb,1,1,3);end
    if isempty(alpha)
        if isscalar(paths)
            frame=double(size(rgb,[1 2]));
        end
        mask=jigsaw_auto.sourceFiles.tableMask(jigsaw_auto.pixels.bytes(rgb));
    else
        mask=alpha>0;
    end
    cc=jigsaw_auto.pixels.components(mask);
    pieces=cell(1,cc.NumObjects);parts=pieces;
    offsets=zeros(cc.NumObjects,3);
    for i=1:cc.NumObjects
        ids=cc.PixelIdxList{i};
        if numel(ids)<64,continue,end
        [y,x]=ind2sub(size(mask),ids);
        rows=min(y):max(y);cols=min(x):max(x);
        part=false(numel(rows),numel(cols));
        part(sub2ind(size(part),y-min(y)+1,x-min(x)+1))=true;
        if isempty(alpha)
            % The tabletop edge detector includes a bright or shadowed rim.
            % Remove up to two pixels, preserving thin or split structures.
            inner = jigsaw_auto.pixels.shrink(jigsaw_auto.pixels.surround(part,[2 2]),ones(5));
            inner = inner(3:end-2,3:end-2);
            regions = jigsaw_auto.pixels.components(inner,4);
            if nnz(inner)>=.9*numel(ids) && regions.NumObjects==1
                part = inner;
            end
        end
        pieces{i}=rgb(rows,cols,:);
        parts{i}=part;
        offsets(i,:)=[k min(x) min(y)];
    end
    origins{k}=offsets(offsets(:,1)>0,:);
    images{k}=pieces(~cellfun(@isempty,pieces));
    masks{k}=parts(~cellfun(@isempty,parts));
end
origins=vertcat(origins{:});
images=[images{:}];masks=[masks{:}];
end
