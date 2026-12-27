function evidence = printContinuity(images,masks,profile,center,span)
% Every piece supplies two halves of a known seam through its center.
% Use these intact pairs to learn the typical variation of ink, local
% contrast and line direction. No source picture or reference is used.
[sides,pitch] = size(profile);
bands = 4;
samples = 6*bands;
tangent = .82*(((1:samples)-.5)/samples-.5);
pixel = (tangent+1)*pitch+.5;
column = (center+span.*tangent+.5)*pitch+.5;
line = interp2(movmean(profile,3,2),column,repmat((1:sides)',1,samples),'linear',0);
% Avoid the mixed foreground/background pixel at a cut. Sample the
% same depth range on each side of the artificial interior seam.
depth = min(2:8,.22*pitch);
width = numel(depth);
outside = complex(column+pitch/2,(.5-line)*pitch+.5);
inside = complex(repmat(pixel,sides,1),repmat(pitch+.5,sides,samples));
point = cat(3,outside+1i*reshape(depth,1,1,[]),inside+1i*reshape(depth,1,1,[]));
color = zeros(sides,samples,2*width,3);
visible = false(sides,samples,2*width);
for k=1:numel(images)
    patch = labkit.image.im2double(images{k});
    mask = double(masks{k});
    for turn=1:4
        side = 4*(k-1)+turn;
        grid = reshape(point(side,:,:),samples,[]);
        alpha = interp2(mask,real(grid),imag(grid),'linear',0);
        visible(side,:,:) = alpha>.85;
        for channel=1:3
            ink = interp2(patch(:,:,channel).*mask,real(grid),imag(grid),'linear',0);
            color(side,:,:,channel) = ink./max(.05,alpha);
        end
        patch = rot90(patch);
        mask = rot90(mask);
    end
end
% Pointwise colour retains thin lines. The regional term compares
% observations in the units of their within-picture variation.
edge = describe(255*color(:,:,1:width,:),visible(:,:,1:width),bands);
known = describe(255*color(:,:,width+1:end,:),visible(:,:,width+1:end),bands);
regional = compatibility(edge,known);
evidence = .7*compare(color(:,:,1:2,:),visible(:,:,1:2))+ ...
    .3*compare(color(:,:,[3 5],:),visible(:,:,[3 5]))+regional;
end

function features = describe(rgb,visible,bands)
% Separate brightness from two colour differences. The components of
% the gradient tensor are unchanged by a half turn across the seam.
light = mean(rgb,4);
warm = rgb(:,:,:,1)-rgb(:,:,:,3);
green = 1.5*(rgb(:,:,:,2)-light);
ink = cat(4,light,warm,green);
mu = pool(ink,visible,bands);
sigma = sqrt(max(0,pool(ink.^2,visible,bands)-mu.^2));
% The tangential sample spacing is about two normal steps. Keep
% both ends of the finite difference stencil on the measured piece.
valid = visible(:,2:end-1,2:end-1) & visible(:,1:end-2,2:end-1) & ...
    visible(:,3:end,2:end-1) & visible(:,2:end-1,1:end-2) & visible(:,2:end-1,3:end);
x = (light(:,3:end,2:end-1)-light(:,1:end-2,2:end-1))/2;
y = light(:,2:end-1,3:end)-light(:,2:end-1,1:end-2);
% Pad the two unsampled endpoints to preserve equal tangent windows.
blank = false(size(visible,1),1,size(visible,3)-2);
valid = [blank valid blank];
x = [blank x blank];
y = [blank y blank];
gradient = pool(cat(4,x.^2,y.^2,sqrt(2)*x.*y),valid,bands);
% A four-level noise floor damps the direction of near-constant ink.
gradient = gradient./sqrt(gradient(:,:,1)+gradient(:,:,2)+4^2);
features = cat(3,mu,sigma,gradient);
end

function average = pool(data,weight,bands)
% One sample at the full-side mean regularizes sparsely visible bands.
n = size(data,1);
dim = size(data,4);
points = size(data,2)/bands;
mass = reshape(sum(reshape(weight,n,points,bands,[]),[2 4]),n,bands);
weighted = reshape(data.*weight,n,points,bands,[],dim);
total = reshape(sum(weighted,[2 4]),n,bands,dim);
prior = sum(total,2)./max(1,sum(mass,2));
average = (total+prior)./(mass+1);
end

function cost = compatibility(edge,known)
[n,bands,dim] = size(known);
opposite = reshape(1:n,4,[]);
opposite = reshape(opposite([3 4 1 2],:),[],1);
delta = reshape(known-known(opposite,end:-1:1,:),[],dim);
covariance = (delta.'*delta)/size(delta,1);
% Shrink correlations toward independent features (one prior sample
% per five observations) and allow two grey levels of sampling noise.
covariance = covariance+.2*diag(diag(covariance))+4*eye(dim);
cost = zeros(n);
for k=1:bands
    a = reshape(edge(:,k,:),n,dim);
    b = reshape(edge(:,bands+1-k,:),n,dim);
    first = a/covariance;
    second = b/covariance;
    distance = sum(first.*a,2)+sum(second.*b,2).'-2*first*b.';
    cost = cost+log1p(max(0,distance)/dim);
end
cost = (cost+cost.')/(2*bands);
end

function cost = compare(color,weight)
% Suppress a common brightness offset, but charge once for the change
% of illumination. The per-channel loss retains differences in hue.
count = sum(weight,3);
values = reshape(sum(color.*weight,3),size(color,1),size(color,2),3)./max(1,count);
sides = size(values,1);
cost = zeros(sides);
noise = .045; % About twelve byte levels on a JPEG edge.
light = .1;   % A tenth of the intensity range across a tabletop.
for k=1:sides
    visible = count>0 & fliplr(count(k,:))>0;
    delta = values-flip(values(k,:,:),2);
    weights = visible./(sum(visible,2)+.001);
    offset = sum(weights.*median(delta,3),2);
    residual = mean((delta-.85*offset).^2,3);
    % Missing samples near an undercut are uncertain, not perfect.
    cost(:,k) = sum(log1p(residual/noise^2).*weights,2)+ ...
        .25*log1p((offset/light).^2)+.5*(1-mean(visible,2));
end
end
