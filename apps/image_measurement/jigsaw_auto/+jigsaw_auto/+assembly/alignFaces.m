function [local,camera,error,profile] = alignFaces(pairs,grid,height,weight,ray)
% One observed profile per side. Joins supply complementary distances
% and exposed edges constrain the page frame. All poses share one camera.
[nSides,count] = size(height);
n = nSides/4;
unit = repmat([1;1i;-1;-1i],n,1);
along = grid.pitch*linspace(-.4,.4,count);
% Resolve offsets along the normal of the observed curve. Smooth its
% derivative before using the tangential component on a noisy contour.
pad = [height(:,[1 1]) height height(:,[end end])];
slope = conv2(pad,[1 2 0 -2 -1],'valid')/(16*(along(2)-along(1)));
normal = unit.*(1-1i*slope);
rotation = (along+slope.*height)*2/grid.pitch;
if grid.shared
    rotation(:) = 0;
end
% A change in perspective moves a point and its local origin together.
% Subtract that common motion before estimating a relative displacement.
i = ceil((1:nSides)'/4);
base = grid.center(i);
direction = normal.*grid.axis(i);
center = jigsaw_auto.assembly.projectPhoto(base,grid.shear,grid.slope);
factor = 1./(1+real(ray*conj(grid.slope)));
offset = 1./(1+real(center*conj(grid.slope)));
stretch = conj(ray.*factor-center.*offset).*conj(direction)/grid.pitch;
q = (ray+grid.shear*conj(ray)).*factor;
grad = (real(base.*conj(direction)).*center.*offset ...
    -real(q.*conj(direction)).*ray.*factor)/(grid.pitch*grid.span);
% Local translation and angle, then common pitch, shear and perspective.
cols = 3*n+5;
A = zeros(nSides*count,cols);
for k=1:n
    rows = (k-1)*4*count+(1:4*count);
    sides = 4*k-3:4*k;
    delta = reshape(normal(sides,:).',[],1);
    A(rows,3*k-2:3*k) = [real(delta) imag(delta) reshape(rotation(sides,:).',[],1)];
end
s = reshape(stretch.',[],1);
p = reshape(grad.',[],1);
A(:,end-4:end) = [-.5*ones(size(p)) real(s) -imag(s) real(p) imag(p)];
gap = reshape(height.',[],1)-grid.pitch/2;
% Add the opposing profile in reverse arclength and count a seam once.
first = reshape((pairs(:,1)-1)*count+(1:count),[],1);
second = reshape((pairs(:,2)-1)*count+(count:-1:1),[],1);
confidence = reshape(weight.',[],1);
confidence(first) = min(confidence(first),confidence(second));
confidence(second) = 0;
fit = A;
fit(first,:) = fit(first,:)+A(second,:);
residual = gap;
residual(first) = residual(first)+gap(second);
% A global warp needs support on several faces. Keep the precision
% prior constant per side when the profile sampling density changes.
penalty = ones(cols,1);
penalty(end-3:end) = [12 12 4 4];
step = zeros(cols,1);
for pass=1:6
    drift = residual+fit*step;
    gain = confidence./(1+(drift/1.2).^2);
    gram = (fit.*gain).';
    step = -(gram*fit+diag(penalty))\(gram*residual);
end
drift = residual+fit*step;
error = mean(abs(drift(confidence>0)));
profile = reshape(gap+A*step,count,nSides).';
local = reshape(step(1:3*n),3,n).';
camera = step(end-4:end);
end
