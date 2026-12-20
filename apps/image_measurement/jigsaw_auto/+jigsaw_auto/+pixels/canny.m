function mask=canny(a,~,thresholds)
% Nonmaximum suppression along the gradient followed by hysteresis.
[gx,gy]=gradient(jigsaw_auto.pixels.gaussian(a,sqrt(2)));
m=hypot(gx,gy);
[x,y]=meshgrid(1:size(a,2),1:size(a,1));
u=gx./max(eps,m);v=gy./max(eps,m);
peak=m>=interp2(m,x+u,y+v,'linear',0)&m>=interp2(m,x-u,y-v,'linear',0);
cc=jigsaw_auto.pixels.components(peak & m>thresholds(1));
mask=false(size(a));
for k=1:cc.NumObjects
    indices=cc.PixelIdxList{k};
    if any(m(indices)>thresholds(2)),mask(indices)=true;end
end
end
