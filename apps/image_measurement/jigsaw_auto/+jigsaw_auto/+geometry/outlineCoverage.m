function coverage = outlineCoverage(image,mask,shift)
% A threshold through a blurred cut can include several pixels of shadow.
% Fit a displacement along the local normal, using observed RGB edges.
% The zero contour is halfway between a foreground and a background pixel.
distance = double(jigsaw_auto.pixels.distance(~mask))-double(jigsaw_auto.pixels.distance(mask));
distance = distance-.5*sign(distance);
[nx,ny] = gradient(jigsaw_auto.pixels.gaussian(distance,.85));
length = max(.3,hypot(nx,ny));
power = zeros(size(mask));
for k=1:3
    channel = jigsaw_auto.pixels.gaussian(double(image(:,:,k)),.65);
    [dx,dy] = gradient(channel);
    power = power+((nx.*dx+ny.*dy)./length).^2;
end
% Normalize a 16-level two-pixel step to unit strength. Weight by the
% cube of its contrast so a clear cut dominates a wider penumbra.
power = power/(3*8^2);
radius = 2;
weight = power.*sqrt(power).*exp(-.5*(distance/radius).^2);
% Share evidence over a three-pixel neighborhood. A weak observation
% should preserve the measured silhouette, including reference holes.
spread = 1.55;
offset = jigsaw_auto.pixels.gaussian(distance.*weight,spread)./ ...
    (.01+jigsaw_auto.pixels.gaussian(weight,spread));
% The distance gradient points inward. Evaluate the optical bias on
% the outward normal only where the boundary is resolved.
x = -nx./length;
y = -ny./length;
bias = shift(1)+shift(2)*x+shift(3)*y+shift(4)*(x.^2-y.^2)+shift(5)*2*x.*y;
% After the gradient fit this field is no longer a signed distance.
% Transport the level set instead of subtracting a length from it.
% Retain one fifth of the measured edge for uncertain side walls.
move = .8*min(2.5,max(0,bias));
[rows,cols] = ndgrid(1:size(mask,1),1:size(mask,2));
level = interp2(distance-offset,cols+x.*move,rows+y.*move,'linear',-1);
coverage = min(1,max(0,.5+level));
end
