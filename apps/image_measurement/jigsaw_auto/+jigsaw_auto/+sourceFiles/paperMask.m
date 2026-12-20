function mask=paperMask(I)
% Estimate a gently shaded paper substrate from all four frame margins.
[h,w,~]=size(I);
[x,y]=meshgrid(single(linspace(-1,1,w)),single(linspace(-1,1,h)));
margin=abs(x)>.98 | abs(y)>.98;
z=[ones(nnz(margin),1,'single') x(margin) y(margin)];
pixels=reshape(single(I),[],3);
border=pixels(margin(:),:);
keep=true(size(z,1),1);
for pass=1:3
    fit=z(keep,:)\border(keep,:);
    residual=max(abs(border-z*fit),[],2);
    keep=residual<=max(12,3*median(residual));
end
% Shadow and paper seams move all three channels together. Require
% either a distinct hue or a luminance step larger than the penumbra.
low=inf(h,w,'single');high=-low;
for c=1:3
    delta=single(I(:,:,c))-(fit(1,c)+fit(2,c)*x+fit(3,c)*y);
    low=min(low,delta);high=max(high,delta);
end
hueFloor=15;brightnessFloor=max(48,4*median(residual));
mask=high-low>hueFloor | low < -brightnessFloor;
mask=jigsaw_auto.pixels.openMask(mask,ones(3));
mask=jigsaw_auto.pixels.closeMask(mask,ones(5));
mask=jigsaw_auto.pixels.fill(mask,'holes');
mask=jigsaw_auto.pixels.retain(mask,256);
end
