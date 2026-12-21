function [mask,region] = fragmentMask(rgb)
% Recover shadow bridges only when a second segmentation independently
% isolates substantial bodies inside the same foreground.
% On a dark neutral desk, the light substrate of a printed page is
% stronger evidence than individual glyphs or reflected light on grain.
gray = mean(single(rgb),3);
depth = min(8,size(gray,1));
border = gray([1:depth end-depth+1:end],:);
if median(border(:))<85 && nnz(gray>160)>.005*numel(gray)
    bright = gray>105;
    page = jigsaw_auto.pixels.fill(jigsaw_auto.pixels.closeMask(bright,ones(9)),'holes');
    page = jigsaw_auto.pixels.retain(page,128);
    bodies = jigsaw_auto.pixels.components(page);
    if bodies.NumObjects>=4 && nnz(page)<.5*numel(page) && ...
            nnz(max(rgb,[],3)-min(rgb,[],3)>24)<.01*nnz(page)
        mask = page;
        region = page;
        return
    end
end
mask = jigsaw_auto.sourceFiles.tableMask(rgb);
region = mask;
cc = jigsaw_auto.pixels.components(mask);
sizes = cellfun(@numel,cc.PixelIdxList);
if isempty(sizes)
    return
end
% A pair joined at a tip can be only a third larger than a wide piece.
if max(sizes)>1.3*median(sizes)
    detail = jigsaw_auto.sourceFiles.detailMask(rgb);
    split = jigsaw_auto.pixels.components(detail);
    smaller = min(cellfun(@numel,split.PixelIdxList));
    if split.NumObjects>cc.NumObjects && smaller>.25*median(sizes) && ...
            nnz(mask & detail)>.80*max(nnz(mask),nnz(detail))
        mask = detail;
    end
end
% Find the transition between the printed face and the background along
% the inward normal. A fixed erosion loses dark print and retains shadows.
seed = mask;
smooth = jigsaw_auto.pixels.box(single(mask),15);
[dx,dy] = gradient(smooth);
band = find(smooth>.06 & smooth<.94 & hypot(dx,dy)>.03);
[h,w] = size(mask);
[y,x] = ind2sub(size(mask),band);
radius = 8;
step = radius./hypot(dx(band),dy(band));
u = round(dx(band).*step);
v = round(dy(band).*step);
inside = max(1,min(h,y+v))+h*(max(1,min(w,x+u))-1);
outside = max(1,min(h,y-v))+h*(max(1,min(w,x-u))-1);
colors = reshape(single(rgb),[],3);
a = colors(inside,:);
b = colors(outside,:);
contrast = sum((a-b).^2,2);
valid = mask(inside) & ~mask(outside) & contrast>30^2;
near = sum((colors(band,:)-b).*(a-b),2)>.5*contrast;
mask(band(valid)) = near(valid);
mask = jigsaw_auto.pixels.fill(jigsaw_auto.pixels.closeMask(mask,ones(3)),'holes');
% A color transition can detach a sliver of shadow. Retain small bodies
% already present in the seed, but do not promote new rim debris to pieces.
parts = jigsaw_auto.pixels.components(mask,4);
for k=1:parts.NumObjects
    ids = parts.PixelIdxList{k};
    if numel(ids)<64 || (numel(ids)<.05*median(sizes) && ~any(seed(ids) & smooth(ids)>.94))
        mask(ids) = false;
    end
end
end
