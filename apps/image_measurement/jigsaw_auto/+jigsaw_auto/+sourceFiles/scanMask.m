function [image,scan] = scanMask(image,background)
% Uniform scans use the margins as a photometric reference. Normalize
% a slow illumination gradient before testing foreground contrast.
samples = reshape(single(image([1:3 end-2:end],:,:)),[],3);
noise = median(max(abs(samples-background),[],2));
probe = jigsaw_auto.pixels.resize(jigsaw_auto.pixels.luminance(image),[96 96],'bilinear');
blocks = reshape(permute(reshape(probe,12,8,12,8),[1 3 2 4]),144,[]);
levels = median(single(blocks));
varying = noise>5 || (max(levels)-min(levels)>20 && nnz(levels>mean(background)+12)>=6);
if varying
    sample = jigsaw_auto.pixels.resize(image,256/max(size(image,[1 2])),'nearest');
    field = jigsaw_auto.pixels.middle(jigsaw_auto.pixels.luminance(sample),[31 31],'symmetric');
    % A dark field can be ink. Inverting it would amplify sensor noise.
    varying = min(field(:))>=40;
    if varying
        gain = median(single(field(:)))./jigsaw_auto.pixels.resize(single(field),size(image,[1 2]),'bilinear');
        image = uint8(single(image).*gain);
        samples = reshape(single(image([1:3 end-2:end],:,:)),[],3);
        background = median(samples,1);
        noise = median(max(abs(samples-background),[],2));
    end
end
delta = zeros(size(image,[1 2]),'single');
for channel=1:3
    delta = max(delta,abs(single(image(:,:,channel))-background(channel)));
end
% Keep the six-noise-level threshold unless pale print on a clean
% mid-tone substrate needs the lower five-noise-level threshold.
level = max(24,6*noise);
if min(background)>80 && (max(background)<=180 || varying) && noise<5
    level = max(10,5*noise);
end
contrast = .5*jigsaw_auto.pixels.expand(delta,ones(3));
mask = delta>max(level,contrast);
bright = min(background)>180 && ~varying;
if bright
    % Penumbrae persist beyond a single anti-aliased boundary pixel.
    sample = delta(1:6:end,1:6:end);
    strong = sample(sample>max(2*level,64));
    if ~isempty(strong)
        band = mask & delta<.4*median(strong);
        if nnz(jigsaw_auto.pixels.openMask(band,ones(3)))>.01*nnz(mask)
            mask = mask & ~band;
        end
    end
end
% Use chroma to reject grey shadows only on consistently coloured ink.
if max(background)-min(background)<8 && min(background)>80 && min(background)<230
    sample = image(1:5:end,1:5:end,:);
    chroma = single(max(sample,[],3)-min(sample,[],3));
    values = chroma(mask(1:5:end,1:5:end));
    if ~isempty(values) && median(values)>16 && std(values)<.45*mean(values) && ...
            mean(values>.35*median(values))>.88
        mask = single(max(image,[],3)-min(image,[],3))>.45*median(values);
    end
end
if level<24
    mask = jigsaw_auto.pixels.closeMask(mask,ones(3));
end
mask = jigsaw_auto.assembly.fillSheet(mask);
if bright
    mask = removeSidewall(image,mask);
end
scan = struct('mask',mask,'bg',background,'noise',noise,'level',level, ...
    'varying',varying,'delta',delta,'contrast',contrast);
end

function mask = removeSidewall(image,mask)
% A common dark sidewall appears as a narrow peak at the perimeter,
% absent inside. Require enough pixels to populate a byte histogram.
rim = jigsaw_auto.pixels.perimeter(mask);
inside = jigsaw_auto.pixels.shrink(mask,ones(9));
if nnz(rim)<=500 || nnz(inside)<=500
    return
end
gray = jigsaw_auto.pixels.luminance(image);
edge = jigsaw_auto.pixels.histogram256(gray(rim))/nnz(rim);
base = jigsaw_auto.pixels.histogram256(gray(inside))/nnz(inside);
[peak,index] = max(movsum(edge-base,9));
if peak>.16 && index-1<median(gray(inside))-16
    wall = abs(single(gray)-(index-1))<=6 & mask & ~inside;
    if nnz(wall)<.22*nnz(mask)
        mask = jigsaw_auto.assembly.fillSheet(mask & ~wall);
    end
end
end
