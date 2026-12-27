function [centers,transforms,offset] = printPlane(image,centers,transforms,scale,pitch)
% The strongest edge can be a cast shadow or the side of a thick tile.
% Estimate where the printed face ends by pooling its colour variation
% across parallel shoulders. In a blurred step the foreground contributes
% half of its interior signal at the cut.
count = numel(scale);
span = pitch*scale;
[normal,signal] = shoulders(image,centers,transforms,span);
x = normal(:,1);
y = normal(:,2);
% A displacement of the light gives a first angular harmonic. The
% difference between axial and transverse spread gives the second.
design = [ones(size(x)) x y x.^2-y.^2 2*x.*y];
% Regularize directions with little support, e.g. aligned pieces.
ridge = .03*size(design,1)*eye(5);
meanInk = reshape(mean(signal,2),4*count,[]);
model = (design.'*design+ridge)\(design.'*meanInk);
ink = signal-reshape(design*model,4*count,1,3,4);
transfer = reshape(mean(ink.*ink(:,:,:,1),[2 3]),4*count,4);
% A bright patch must not dominate. Suppress faces without a measurable
% signal above a 12-level noise floor.
transfer = transfer./(transfer(:,1)+12^2);
coeff = (design.'*(design.*transfer(:,1))+ridge)\(design.'*transfer);
profile = design*coeff;
% Linearize about the optical edge using a three-pixel baseline.
% Require a drop of at least 15% to extrapolate its position.
shift = 3*(.5*profile(:,1)-profile(:,3))./max(.15,profile(:,2)-profile(:,4));
offset = (design.'*design+ridge)\(design.'*min(2.5,max(0,shift)));
shift = min(2.5,max(0,design*offset));
for k=1:count
    rows = 4*k-3:4*k;
    axes = transforms(:,:,k)*span(k);
    width = sum(normal(rows(1:2),:).*axes.',2);
    inward = shift(rows)./[width;width];
    move = (inward(3:4)-inward(1:2))/2;
    centers(k,1:2) = centers(k,1:2)+(axes*move).';
    transforms(:,:,k) = transforms(:,:,k)*diag(1-inward(1:2)-inward(3:4));
end
% Pool the metric once more after the optical measurement, preserving
% the independently observed rotations and some local scale variation.
field = jigsaw_auto.geometry.planeFit(centers,transforms,scale,zeros(size(scale)));
transforms = .4*transforms+.6*field;
centers(:,3) = reshape(atan2(transforms(2,1,:),transforms(1,1,:)),[],1);
end

function [normal,signal] = shoulders(image,centers,transforms,span)
% Trace directed rays from four pixels inside the face to intact table.
% Sample both straight flanks, outside the central tab and corner tips.
flank = linspace(.28,.44,9);
[t,d] = ndgrid([flank -flank],[-4 -1.5 0 1.5 4.5]);
normal = zeros(4*numel(span),2);
x = zeros(size(normal,1),numel(t));
y = x;
for k=1:numel(span)
    side = transforms(:,:,k)*span(k);
    along = [side(:,2) -side(:,1) -side(:,2) side(:,1)];
    out = [side -side];
    rays = [along(2,:);-along(1,:)]./sqrt(sum(along.^2,1));
    rows = 4*k-3:4*k;
    normal(rows,:) = rays.';
    x(rows,:) = centers(k,1)+out(1,:).'/2+along(1,:).'*t(:).'+rays(1,:).'*d(:).';
    y(rows,:) = centers(k,2)+out(2,:).'/2+along(2,:).'*t(:).'+rays(2,:).'*d(:).';
end
signal = zeros(size(x,1),size(t,1),3,4);
for c=1:3
    samples = interp2(single(image(:,:,c)),x,y,'linear',0);
    samples = reshape(double(samples),size(x,1),size(t,1),5);
    signal(:,:,c,:) = samples(:,:,1:4)-samples(:,:,5);
end
end
