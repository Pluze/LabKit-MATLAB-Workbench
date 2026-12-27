function group = photographBodies(image,first,onMat,subtle,progress,advance)
% Generate independent proposals in a common pixel frame. No body count
% or grid factorization is used to pick a favorite substrate model.
masks = cell(1,0);
if onMat
    masks{end+1} = first;
end
if ~isempty(subtle) && ~isequal(first,subtle)
    masks{end+1} = subtle;
end
border = single(image([1:3 end-2:end],:,2));
if median(border(:))>=190
    masks{end+1} = jigsaw_auto.sourceFiles.paperMask(image);
end
firstSlot = numel(masks)+1;
masks = [masks cell(1,4)];
for mode=0:3
    progress(sprintf('Measuring colour and texture %d of 4',mode+1));
    if mode==0 && ~onMat
        mask = first;
    else
        mask = jigsaw_auto.sourceFiles.tableMask(image,mode);
    end
    if ~any(cellfun(@(prior) isequal(prior,mask),masks))
        masks{firstSlot+mode} = mask;
    end
    advance(.05*(mode+1));
end
masks = masks(~cellfun(@isempty,masks));
masks{end+1} = jigsaw_auto.sourceFiles.detailMask(image);
[cuts,paint] = jigsaw_auto.sourceFiles.textureContrast(image);
masks = [masks {cuts paint}];
progress('Comparing piece outlines across the photograph');
group = jigsaw_auto.assembly.observedBodies(image,masks);
end
