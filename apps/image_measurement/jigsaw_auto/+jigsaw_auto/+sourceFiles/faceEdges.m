function out = faceEdges(rgb,mask)
% Search one blur radius along the coarse outline's inward normal.
radius = 7;
span = 2*radius+1;
smooth = jigsaw_auto.pixels.box(single(mask),span);
[dx,dy] = gradient(smooth);
strength = hypot(dx,dy);
% Exclude flat interiors and unreliable normals at narrow necks.
ids = find(smooth>.04 & smooth<.96 & strength>.025);
[h,w] = size(mask);
[row,col] = ind2sub([h w],ids);
best = zeros(size(ids));
shift = best;

% Retain a third of the neutral signal so shadows have less influence
% than a change in printed color. Pool gradients over a pixel each way.
color = single(rgb);
color = color-.65*mean(color,3);
energy = zeros(h,w);
for k=1:3
    [gx,gy] = gradient(color(:,:,k));
    energy = energy+gx.^2+gy.^2;
end
energy = jigsaw_auto.pixels.box(energy,3);
for offset=-(radius+1):radius+1
    y = round(row+offset*dy(ids)./strength(ids));
    x = round(col+offset*dx(ids)./strength(ids));
    site = max(1,min(h,y))+h*(max(1,min(w,x))-1);
    distance = (smooth(site)-.5)*span;
    vote = energy(site)./(1+(distance/radius).^2);
    change = vote>best;
    shift(change) = offset;
    best(change) = vote(change);
end
out = mask;
out(ids) = shift<=0;
% Discard single-pixel noise and sub-fragment islands before bridging
% narrow glare breaks. Trim one pixel of the outermost paper rim.
out = jigsaw_auto.pixels.openMask(out,ones(2));
out = jigsaw_auto.pixels.fill(jigsaw_auto.pixels.closeMask(out,ones(5)),'holes');
out = jigsaw_auto.pixels.retain(out,64);
out = jigsaw_auto.pixels.fill(jigsaw_auto.pixels.closeMask(out,ones(11)),'holes');
out = jigsaw_auto.pixels.shrink(out,ones(3));
end
