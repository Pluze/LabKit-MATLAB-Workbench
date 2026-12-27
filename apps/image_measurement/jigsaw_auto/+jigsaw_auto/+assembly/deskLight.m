function [image,spread] = deskLight(rgb,desk)
% Fit a gradual gain on the exposed desk. Ignore clipped observations,
% the shadow around each piece and isolated highlights in the fit.
gray = mean(rgb,3);
[h,w] = size(gray);
visible = desk;
desk = conv2(double(~desk),ones(15),'same')==0;
x = ((1:w)-(w+1)/2)/w;
y = ((1:h)'-(h+1)/2)/h;
sampled = false(h,w);
sampled(1:3:end,1:3:end) = true;
[i,j] = find(sampled & desk & gray<.985 & gray>.035);
image = rgb;
spread = 0;
if numel(i)<32
    return
end
design = [ones(numel(i),1) reshape(x(j),[],1) y(i)];
level = gray(sub2ind([h w],i,j));
weight = ones(numel(i),1);
for pass=1:5
    rows = (design.*weight).';
    fit = (rows*design+1e-6*eye(3))\(rows*level);
    weight = 1./(1+((design*fit-level)/.035).^2);
end
field = fit(1)+x*fit(2)+y*fit(3);
gain = max(.5,field/max(.1,fit(1)));
% Variation across the pieces bounds how much of a measured seam
% gradient could come from illumination rather than the image.
spread = std(gain(~desk));
% Estimate a smooth reflection field from the exposed surface, without
% treating clipped highlights as measurements of their true intensity.
% The grid spacing spans several cuts in a typical photograph and is
% also the standard deviation of each overlapping Gaussian basis.
surface = conv2(double(~visible),ones(9),'same')==0;
spacing = 1/12;
sampled(:) = false;
step = max(2,round(max(h,w)/90));
sampled(1:step:end,1:step:end) = true;
[i,j] = find(surface & sampled);
if isempty(i)
    image = rgb./gain;
    return
end
centers = -.5:spacing:.5;
horizontal = exp(-.5*((x.'-centers)/spacing).^2);
vertical = exp(-.5*((y-centers)/spacing).^2);
% Use a separable basis for evaluation. Only the sampled observations
% need one entry per two-dimensional basis function.
basis = reshape(vertical(i,:).*reshape(horizontal(j,:),numel(i),1,[]),numel(i),[]);
sensors = sub2ind([h w],i,j);
% White light changes a dark surface more than a pale one. If less
% than a tenth of the intensity range remains, cap noise amplification.
signal = (gray(sensors)./gain(sensors)-fit(1))/max(.1,1-fit(1));
noise = max(.01,.7*median(abs(signal-median(signal))));
% One weakly regularizing sample per patch, stronger on textured desks.
penalty = max(1,noise/.035)*.03*numel(i)/size(basis,2);
ridge = penalty*eye(size(basis,2));
weight = ones(numel(i),1);
for pass=1:4
    rows = (basis.*weight).';
    model = (rows*basis+ridge)\(rows*signal);
    estimate = basis*model;
    weight = 1./(1+((signal-estimate)/max(.025,2*noise)).^2);
    weight(gray(sensors)>.979 & estimate>signal) = 0;
end
field = vertical*reshape(model,numel(centers),[])*horizontal.';
% Remove only the excess beyond the typical surface variation.
% Even in a broad reflection at least half the colour must be observed.
glow = max(0,min(.5,field)-noise);
image = (rgb./gain-glow)./(1-glow);
end
