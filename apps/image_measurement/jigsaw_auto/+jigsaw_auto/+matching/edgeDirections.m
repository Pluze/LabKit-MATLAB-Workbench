function observation = edgeDirections(image,centers,transforms,span,masks)
% Compare the RGB gradients in the photograph, independently of the cut
% mask. A filled socket can still be visible as an interrupted shoulder.
% Use the same 64 samples per pitch for every source resolution. Padding
% isolates the convolution kernels on neighboring strips in the batch.
half = 24;
side = 2*half;
samplesPerPitch = 64;
axis = ((1:side)-half-.5)/samplesPerPitch;
[tangent,normal] = meshgrid(axis,axis-.5);
x = [tangent -normal -tangent normal];
y = [normal tangent -normal -tangent];
pixels = zeros(side,side,4*size(centers,1),3,'single');
coverage = zeros(size(pixels,[1 2 3]),'single');
pitch = size(masks{1},1)/2;
mx = pitch*(1+x)+.5;
my = pitch*(1+y)+.5;
for k=1:size(centers,1)
    alpha = interp2(single(masks{k}),mx,my,'linear',0);
    coverage(:,:,4*k-3:4*k) = reshape(alpha,side,side,4);
    basis = transforms(:,:,k)*span(k);
    u = centers(k,1)+x*basis(1,1)+y*basis(1,2);
    v = centers(k,2)+x*basis(2,1)+y*basis(2,2);
    cols = max(1,floor(min(u(:)))):min(size(image,2),ceil(max(u(:))));
    rows = max(1,floor(min(v(:)))):min(size(image,1),ceil(max(v(:))));
    for c=1:3
        patch = single(image(rows,cols,c));
        samples = interp2(patch,u-cols(1)+1,v-rows(1)+1,'linear',0);
        pixels(:,:,4*k-3:4*k,c) = reshape(samples,side,side,4);
    end
end
% The structure tensor retains direction across a reversal of contrast.
% Saturation at a typical 18-level cut prevents one highlight dominating.
[xx,yy,xy] = tensor(reshape(pixels,side,[],3));
through = reshape(yy,side,side,[]);
through = reshape(max(through(abs(axis)<.047,:,:),[],1),side,[]);
% The weakest five-sample run through the middle must still carry a
% horizontal boundary. Compare it to the average over the same region.
central = abs(axis)<.175;
meanLine = movmean(through,5,1);
observation.continuity = (min(meanLine(central,:),[],1)./max(.05,mean(through(central,:),1))).';
% Most edges share a horizontal shoulder. Emphasize off-axis evidence
% from the tab, tapering out to the same footprint as the contour model.
tip = min(1,max(0,(.31-abs(axis))/.09)).*(.3+.7*min(1,abs(axis)/.07));
wing = min(1,max(0,(.31-abs(axis))/.13));
window = sqrt(tip.'*wing);
% Condition the directional response on its surroundings. A gradient
% inside a busy print is common. The same response at a boundary is
% evidence for the cut. Average over two and four camera samples.
alpha = jigsaw_auto.pixels.gaussian(reshape(coverage,side,[]),2);
density = jigsaw_auto.pixels.gaussian(xx+yy,4);
% Retain optical information even where segmentation lost the tab.
weight = (.7+4*alpha.*(1-alpha))./(.25+density);
[front,back] = signature(xx.*weight,yy.*weight,xy.*weight,window);
observation.agreement = front.'*back;
observation.axis = axis;
observation.profile = fitTabFamily(coverage,axis,samplesPerPitch,front,window);
end

function profile = fitTabFamily(coverage,axis,pitch,front,window)
% Estimate a typical tab from this sheet, including inverted sockets.
% Align by the first moment of the cut so a range of tab positions
% does not blur the neck. Trim corners before taking the median.
side = numel(axis);
inside = abs(axis)<.28;
cuts = reshape(sum(double(coverage(inside,:,:))-.5,1),side,[])/pitch;
polarity = 2*(sum(cuts(inside,:),1)>0)-1;
taper = min(1,max(0,(.29-abs(axis.'))/.07));
mass = max(0,cuts.*polarity-.025).*taper;
center = polarity.*(axis*mass)./(sum(mass,1)+.001);
shift = round(pitch*min(.14,max(-.14,center)));
bend = std(cuts(inside,:),1,1);
% Exclude straight sides before estimating the family. On small
% puzzles more than half the edges can be straight. A displacement
% below one sample is indistinguishable from rasterization noise.
resolved = bend>=1/pitch;
if ~any(resolved)
    profile = zeros(size(front,2),side);
    return
end
% Use an observed median so the family always has a representative.
ordered = sort(bend(resolved));
typical = ordered(ceil(numel(ordered)/2));
keep = find(resolved & bend>=.55*typical & bend<=1.65*typical);
half = side/2;
samples = zeros(half,side,numel(keep));
for k=1:numel(keep)
    index = keep(k);
    mask = double(coverage(:,:,index));
    if polarity(index)<0
        mask = 1-rot90(mask,2);
    end
    columns = mod((0:side-1)+shift(index),side)+1;
    samples(:,:,k) = mask(1:half,columns);
end
tip = median(samples,3).*taper.';
prototype = [(tip+fliplr(tip))/2;ones(half,side)];

% The unoccluded shoulders already set the normal position. Allow the
% center to move one eighth pitch and each dimension to vary by 20%.
[shift,width,height] = ndgrid(-8:2:8,[.8 1 1.2],[.8 1 1.2]);
x = (pitch*axis.'-shift(:).')./width(:).';
y = pitch*axis.'./height(:).';
x = repmat(reshape(x,1,[]),side,1);
y = repelem(y,1,side);
views = interp2(prototype,x+half+.5,y+half+.5,'linear',0);
views(y>0) = 1;
% Turning a tab through a half turn and complementing it gives a socket.
% Its gradient tensor is the spatial reversal of the tab tensor.
flat = repmat(axis.'>0,1,side);
[xx,yy,xy] = tensor(single(255*[views flat]));
[direct,opposite] = signature(xx,yy,xy,window);
scores = front.'*[direct(:,1:end-1) opposite(:,1:end-1) direct(:,end)];
% Compare the best fit of each class. Average the configurations
% within each class so the single straight template has a fair vote.
temperature = .04;
weights = exp((scores-max(scores,[],2))/temperature);
count = numel(shift);
for first=[1 count+1]
    ids = first:first+count-1;
    w = weights(:,ids);
    weights(:,ids) = w.*(max(w,[],2)./sum(w,2));
end
weights = weights./sum(weights,2);
edges = reshape(sum(views(abs(axis)<.30,:)-.5,1),side,[]).'/pitch;
profile = weights(:,1:end-1)*[edges;-fliplr(edges)];
end

function [front,back] = signature(xx,yy,xy,window)
[front,back] = descriptor(xx,window);
[a,b] = descriptor(yy,window);
[c,d] = descriptor(xy,window);
front = double([front;a;c]);
back = double([back;b;d]);
power = max(.1,sqrt(sum(front.^2,1)));
front = front./power;
back = back./power;
end

function [xx,yy,xy] = tensor(samples)
xx = zeros(size(samples,[1 2]),'single');
yy = xx;
xy = xx;
for c=1:size(samples,3)
    channel = jigsaw_auto.pixels.gaussian(samples(:,:,c),.55);
    dx = conv2(channel,[1 0 -1],'same');
    dy = conv2(channel,[1;0;-1],'same');
    xx = xx+dx.^2;
    yy = yy+dy.^2;
    xy = xy+dx.*dy;
end
weight = 1./(xx+yy+size(samples,3)*18^2);
% A one-sample spread admits subpixel drift of either observation.
xx = jigsaw_auto.pixels.gaussian(xx.*weight,.9);
yy = jigsaw_auto.pixels.gaussian(yy.*weight,.9);
xy = jigsaw_auto.pixels.gaussian(sqrt(2)*xy.*weight,.9);
end

function [front,back] = descriptor(signal,window)
side = size(window,1);
% Pool 2-by-2 blocks before comparing complementary quarter turns.
signal = reshape(signal,side,side,[]).*single(window);
paired = reshape(signal,2,side/2,2,side/2,[]);
front = reshape(mean(paired,[1 3]),side^2/4,[]);
back = flipud(front);
end
