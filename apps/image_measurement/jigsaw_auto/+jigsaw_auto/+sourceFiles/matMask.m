function [mask,subtle,housing] = matMask(image)
% Infer the support surface inside a frame, even under broad highlights.
% The largest smooth connected patch supplies colour samples. A coarse
% estimate remains in force wherever a finer window sees too little mat.
mask = [];
subtle = [];
housing = [];
dims = size(image,[1 2]);
step = max(1,ceil(max(dims)/700));
probe = single(image(1:step:end,1:step:end,:));
variation = zeros(size(probe,[1 2]),'single');
for channel=1:3
    padded = jigsaw_auto.pixels.surround(probe(:,:,channel),[1 1],'replicate');
    total = conv2(padded,ones(3),'valid');
    span = jigsaw_auto.pixels.expand(total,ones(5))-jigsaw_auto.pixels.shrink(total,ones(5));
    variation = max(variation,span);
end
% Allow proportionally larger gradients above a 115-level reflection.
% Keep the 3-by-3 sums and the RGB sum integral through a single
% division. Rounding the means first can split a connected surface
% exactly halfway between two sixteenths of a byte level.
white = 3*115;
light = max(white,sum(probe,3));
variation = round((16*white)*variation./(9*light))/16;
noise = jigsaw_auto.assembly.qtl(variation,.30);
% The weakest third of the field must be smoother than the sensor
% threshold. A woven pattern needs the texture model, even if a dark
% stripe on the cloth looks like the edge of a mat.
floorLevel = 12;
if noise>floorLevel
    return
end
limit = max(1.5*floorLevel,2.7*noise);
parts = jigsaw_auto.pixels.components(variation<limit);
if isempty(parts.PixelIdxList)
    return
end
[count,largest] = max(cellfun(@numel,parts.PixelIdxList));
% Fewer samples than a quarter of the frame leave the field unconstrained.
if count<numel(variation)/4
    return
end
support = zeros(size(variation),'single');
support(parts.PixelIdxList{largest}) = 1;
colors = reshape(probe,[],3);
center = median(colors(parts.PixelIdxList{largest},:),1);
field = repmat(reshape(center,1,1,3),size(support));
radius = round(min(size(support))/7);
% Weight a window fully once a sixth of it contains measured samples.
for scale=1:5
    span = 2*radius+1;
    mass = movmean(movmean(support,span,1),span,2);
    for channel=1:3
        signal = support.*probe(:,:,channel);
        total = movmean(movmean(signal,span,1),span,2);
        base = field(:,:,channel);
        field(:,:,channel) = base+(total-mass.*base)./max(1/6,mass);
    end
    radius = max(4,round(radius/2));
end
score = deviations(image,field);
% A quarter of the observed strong colour response retains a blurred
% silhouette while rejecting grain. Keep a 12-level sensor noise floor.
threshold = max(floorLevel,jigsaw_auto.assembly.qtl(score(1:step:end,1:step:end),.95)/4);
[mask,housing] = silhouettes(score,threshold,false);
% An exposed bezel can set the upper quantile even when the print is
% almost the same shade as the mat. Test the noise floor separately and
% allow one missing edge pixel across a blurred low-contrast contour.
if nargout>1
    subtle = silhouettes(score,floorLevel,true);
end
end

function [mask,housing] = silhouettes(score,threshold,bridge)
mask = [];
dims = size(score);
seed = jigsaw_auto.pixels.openMask(score>threshold,ones(3));
% Discard the frame before filling holes. A black housing can enclose
% every piece, including otherwise unambiguous ones.
parts = jigsaw_auto.pixels.components(seed);
housing = false(dims);
for k=1:parts.NumObjects
    ids = parts.PixelIdxList{k};
    [y,x] = ind2sub(dims,ids);
    if any(x==1 | x==dims(2) | y==1 | y==dims(1))
        housing(ids) = true;
        seed(ids) = false;
    elseif numel(ids)<128
        seed(ids) = false;
    end
end
if bridge
    seed = jigsaw_auto.pixels.closeMask(seed,ones(3));
end
if any(seed(:))
    mask = jigsaw_auto.sourceFiles.separateCores(jigsaw_auto.pixels.fill(seed,'holes'),seed);
end
end

function score = deviations(image,field)
% Distance from the locally observed RGB ray, allowing up to 30 percent
% cast shadow and slight extra reflection. Two chroma dimensions remain.
dims = size(image,[1 2]);
score = zeros(dims,'single');
% At full resolution use two scalar planes for the fitted gain.
dotProduct = zeros(dims,'single');
power = ones(dims,'single');
for channel=1:3
    plane = jigsaw_auto.pixels.resize(field(:,:,channel),dims,'bilinear');
    dotProduct = dotProduct+plane.*single(image(:,:,channel));
    power = power+plane.^2;
end
gain = min(1.06,max(.7,dotProduct./power));
for channel=1:3
    plane = jigsaw_auto.pixels.resize(field(:,:,channel),dims,'bilinear');
    score = score+(single(image(:,:,channel))-plane.*gain).^2;
end
score = jigsaw_auto.pixels.box(sqrt(score/2),3);
end
