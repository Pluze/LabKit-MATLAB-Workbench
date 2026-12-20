function sheet = detailSheet(path,image,progress,live)
% Use a complete, compact frame as independent evidence for a fine mask.
progress('Checking fine detail around disputed outlines');
mask = jigsaw_auto.sourceFiles.detailMask(image);
sheet = jigsaw_auto.assembly.largeSheet(path,progress,@(~)[],live,[],[], ...
    'auto',false,struct('mask',mask));
if ~isfield(sheet,'frameSupport') || ~jigsaw_auto.assembly.compactGrid(size(sheet.centers,1))
    sheet = [];
end
end
