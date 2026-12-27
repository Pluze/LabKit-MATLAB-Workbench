function [cost,rim] = tabCosts(images,masks,profile,observation)
% Compare both sides of a cut in shoulder coordinates. A camera can
% displace the measured center of a piece without moving the tab on it.
profile = double(profile);
observedProfile = profile;
[sides,pitch] = size(profile);
axis = ((1:pitch)-.5)/pitch-.5;
if ~isempty(observation)
    % The optical fit estimates only the central cut. Preserve the
    % individual corners and a quarter of the unmodeled variation.
    estimate = interp2(observation.axis,(1:sides).',observation.profile, ...
        repmat(axis,sides,1),repmat((1:sides).',1,pitch),'linear',0);
    weight = .75*min(1,max(0,(.315-abs(axis))/.06));
    profile = profile+weight.*(estimate-profile);
end
% Measure the tangent short of the outer corners, where a chipped
% tip can pull the slope away from the straight part of the shoulder.
wing = axis>.255 & axis<.42;
[right,left] = shoulders(profile,wing);
level = (right+left)/2+((right-left)/(2*mean(axis(wing)))).*axis;
% The end of a side is constrained by the adjacent shoulder, even
% if a lost corner clipped the silhouette itself.
id = (1:sides)';
next = id+1-4*(mod(id,4)==0);
previous = id-1+4*(mod(id,4)==1);
[right,left] = shoulders(profile,axis>.275 & axis<.45);
span = 1+left(next)+right(previous);
mid = (left(next)-right(previous))/2;
x = (axis-mid)./max(.75,span);
% The optical fit has already placed each shoulder. Limit any
% correction from the segmented silhouette to about one pixel at
% the coarsest useful print size. A bridge can otherwise reverse a tab.
tolerance = .025;
h = profile-tolerance*tanh(level/tolerance);
inner = abs(axis)<.25;
polarity = 2*(mean(h(:,inner),2)>0)-1;
% Mask corners, tapering the last five percent of the pitch. Ignore
% shoulder jitter inside one pixel on a 30-pixel face.
window = min(1,max(0,(.31-abs(x))/.06));
signed = polarity.*h;
tab = max(0,signed-.035).*window;
mass = sum(tab,2)+.001;
center = sum(tab.*x,2)./mass;
radius = sqrt(sum(tab.*(x-center).^2,2)./mass);
depth = mean(maxk(signed.*window,max(2,round(.06*pitch)),2),2);
% A tilted but straight edge is still a rim. Test the center away from
% the corners against a line, in units of both optical and tab height.
keep = abs(axis)<.28;
t = axis(keep);
core = profile(:,keep);
bend = std(core-((core*t.')/sum(t.^2))*t,1,2);
limit = min(.3*median(bend),1.5/pitch);
flat = bend<limit;
sizeFeatures = [radius depth];
for direction=[-1 1]
    % Defocus widens a tab while narrowing the complementary socket.
    group = polarity==direction;
    measured = group & bend>.6*median(bend);
    if any(measured)
        sizeFeatures(group,:) = sizeFeatures(group,:)-median(sizeFeatures(measured,:),1);
    end
end
% A one-pixel tangential error moves a radius by half a pixel.
% Reversing the tangent negates the signed center, not the width.
center = center.*polarity;
lateral = (center-center.')*pitch;
width = 2*pitch*(sizeFeatures(:,1)-sizeFeatures(:,1).');
height = pitch*(sizeFeatures(:,2)-sizeFeatures(:,2).')/1.5;
displacement = lateral.^2+.5*(width.^2+height.^2);
texture = jigsaw_auto.matching.printContinuity(images,masks,observedProfile,mid,span);
% With no raw camera image (the cut-tile example), the silhouette
% is exact. A photographed socket filled in by segmentation should
% lose its rim vote if the straight shoulder disappears in the middle.
if isempty(observation)
    agreement = 0;
else
    % Require a straight gradient through most of the shoulder.
    % Soften the classification over the range of one cut-width error.
    straight = (double(observation.continuity)-.30)/.50;
    planar = (2*limit-bend)/max(eps,1.3*limit);
    flat = min(1,max(0,planar)).*min(1,max(0,straight));
    agreement = observation.agreement;
end
% An optical match can outweigh one uncertain polarity and a pair
% of discontinuous endpoints. The contour and its image share noise,
% so downweight the correlated radius, depth and lateral measurements.
polarityCost = 2;
rimCost = 3;
directionGain = 4;
contourWeight = .4;
breaks = abs(flat(next)-flat(previous).');
raw = texture+polarityCost*(polarity==polarity.')+ ...
    rimCost*(flat+flat.')-directionGain*agreement;
same = ceil(id/4)==ceil(id.'/4);
raw(same) = inf;
% Estimate the scale before pricing displacement. A pair must win from
% both directions on print, polarity and optical evidence alone.
variance = 1;
if ~isempty(observation)
    eligible = raw;
    eligible(flat>.5,:) = inf;
    eligible(:,flat>.5) = inf;
    [best,peer] = min(eligible,[],2);
    mutual = find(isfinite(best) & peer(peer)==id);
    if ~isempty(mutual)
        % Two independently localized edges each contribute at least
        % half a pixel of uncertainty, even in a very clean photograph.
        minimumVariance = 2*.5^2;
        errors = displacement(mutual+sides*(peer(mutual)-1));
        variance = max(minimumVariance,median(errors));
    end
end
raw = raw+contourWeight*log1p(displacement/variance);
% Price an observed contact against exposing both sides. A single
% false nearest neighbor cannot determine the scale.
rank = jigsaw_auto.matching.mateCount(sides);
near = mink(raw,rank,2);
exposure = near(:,end);
exposure(flat>.5) = median(exposure);
cost = min(directionGain,raw-.5*(exposure+exposure.'))+breaks+breaks.';
cost(same) = inf;
rim = -rimCost*flat;
end

function [right,left] = shoulders(profile,wing)
right = median(profile(:,wing),2);
left = median(profile(:,fliplr(wing)),2);
end
