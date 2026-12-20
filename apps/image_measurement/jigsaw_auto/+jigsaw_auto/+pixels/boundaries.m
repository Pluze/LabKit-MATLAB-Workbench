function loops=boundaries(a,~,~)
% Ordered foreground pixels nearest each outer contour.
cc=jigsaw_auto.pixels.components(a);
loops=cell(1,cc.NumObjects);
for k=1:cc.NumObjects
    mask=false(size(a));
    mask(cc.PixelIdxList{k})=true;
    mask=jigsaw_auto.pixels.surround(jigsaw_auto.pixels.fill(mask,'holes'),[1 1]);
    curve=contourc(double(mask),[.5 .5]);
    coords=curve([2 1],2:curve(2,1)+1)';
    p=floor(coords);
    upper=~mask(sub2ind(size(mask),p(:,1),p(:,2)));
    p(upper,:)=ceil(coords(upper,:));
    loops{k}=p([true;any(diff(p)~=0,2)],:)-1;
end
end
