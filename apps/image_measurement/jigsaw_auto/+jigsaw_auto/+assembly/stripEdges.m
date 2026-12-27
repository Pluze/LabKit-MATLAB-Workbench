function [center,axis,width,height,trace] = stripEdges(gray,plane,center,axis,width,height,neutral)
% Estimate both lines across the full cut. A dark glyph touching
% the rim can look like a hole in the page on a thresholded image.
if neutral
    gray = mean(gray,3);
end
n = numel(center);
count = 120;
along = ((1:count)-.5)/count-.5;
line = center.'+1i*(axis.*height).'.*along;
offset = (axis.*width).'/2;
[delta,clear] = crossings(gray,plane,[line+offset;line-offset],[axis -axis].');
% A through-going stroke should not pull a straight edge inwards.
% Use white observations, with Cauchy weights on a one-pixel residual.
weight = clear;
for iteration=1:4
    p = weight./max(eps,sum(weight,2));
    meanY = p*along.';
    meanX = sum(p.*delta,2);
    slope = sum(p.*(delta-meanX).*along,2)./max(eps,p*(along.^2).'-meanY.^2);
    side = meanX-slope.*meanY;
    residual = delta-side-slope.*along;
    weight = clear./(1+residual.^2);
end
trace = [];
if ~neutral
    % Remove the independent line and perspective trend. Opposite
    % cut profiles should then be complementary, read end to end.
    span = 11;
    trace = movmean(weight.*residual,span,2)./max(.015,movmean(weight,span,2));
    trace(n+1:end,:) = fliplr(trace(n+1:end,:));
end
side = side.';
slope = slope.';
center = center+axis.*(side(1:n)-side(n+1:end))/2;
axis = axis.*exp(-.5i*(slope(1:n)-slope(n+1:end))./height);
width = width+side(1:n)+side(n+1:end);
% Avoid the two corners when locating the page ends. A common row
% grid needs the first and last paper rows even on slightly tilted cuts.
line = center.'+(axis.*width).'.*linspace(-.3,.3,11);
offset = 1i*(axis.*height).'/2;
delta = crossings(gray,plane,[line+offset;line-offset],1i*[axis -axis].');
local = sort(delta,2);
tip = local(:,ceil(2*size(delta,2)/3)).';
if ~neutral
    tip = median(delta,2).';
end
center = center+1i*axis.*(tip(1:n)-tip(n+1:end))/2;
height = height+tip(1:n)+tip(n+1:end);
end

function [offset,clear] = crossings(gray,plane,edge,normal)
% Locate the half-contrast point on a half-pixel grid. Estimate the
% local paper and desk on this same ray so lighting can vary along it.
[n,count] = size(edge);
if size(gray,3)==3
    [delta,weight] = jigsaw_auto.assembly.edgeTransition(gray,plane.origin, ...
        plane.metric*edge(:),repmat(normal,count,1),plane.shear,plane.slope,4,2.75);
    offset = reshape(delta,n,count)/plane.metric;
    clear = reshape(weight,n,count).^2;
    return
end
depth = -4:.5:4;
z = edge(:)+repmat(normal,count,1).*depth;
q = jigsaw_auto.assembly.projectPhoto(plane.metric*z,plane.shear,plane.slope)+plane.origin;
x = max(1,min(size(gray,2),real(q)));
y = max(1,min(size(gray,1),imag(q)));
tone = interp2(gray,x,y,'linear');
paper = max(tone(:,1:5),[],2);
desk = median(tone(:,end-2:end),2);
level = (paper+desk)/2;
% Contrast 1.5 pixels inside the cut, relative to the white paper
% visible on this edge. Suppress observations darker by half or more.
peak = sort(reshape(paper,n,count),2);
white = peak(:,ceil(.8*count));
background = reshape(desk,n,count);
light = reshape(tone(:,6),n,count);
fraction = (light-background)./max(eps,white-background);
clear = max(.001,min(1,max(0,fraction)).^6);
contrast = tone-level;
k = max((contrast>=0).*(1:numel(depth)),[],2);
k = min(numel(depth)-1,max(1,k));
rows = numel(k);
idx = (1:rows).'+rows*(k-1);
fraction = contrast(idx)./max(eps,contrast(idx)-contrast(idx+rows));
% Do not let distant ink or a second strip shift the line by more
% than the two-pixel uncertainty in the segmented body.
shift = depth(1)+.5*(k-1+fraction);
offset = reshape(max(-2,min(2,shift)),n,count);
end
