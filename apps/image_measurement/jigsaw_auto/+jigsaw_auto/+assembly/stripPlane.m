function result = stripPlane(cuts)
% Use the common uncut page height to constrain perspective. Widths and
% rotations may differ. Never stretch a source independently to fit a seam.
result = [];
n = numel(cuts.images);
if n<4 || isempty(cuts.frame)
    return
end
ends = zeros(n,2);
for k=1:n
    [center,unit,height,width] = stripAxis(cuts.masks{k});
    % A long straight body must occupy most of its fitted rectangle.
    if height<4*width || nnz(cuts.masks{k})<2*width*height/3
        return
    end
    offset = cuts.origins(k,2:3)-(fliplr(cuts.frame)+1)/2;
    ends(k,:) = center+complex(offset(1),offset(2))+[-1 1]*unit*height/2;
end
tilt = equalLengths(ends/max(cuts.frame));
[tiles,masks] = jigsaw_auto.assembly.rectifyCuts( ...
    cuts.images,cuts.masks,cuts.origins,cuts.frame,tilt);
if isempty(masks)
    return
end
centers = zeros(1,n);
units = centers;
heights = centers;
widths = centers;
for k=1:n
    [centers(k),axis,heights(k),widths(k)] = stripAxis(masks{k});
    units(k) = -1i*axis;
    tiles{k} = labkit.image.im2double(tiles{k});
end
height = round(median(heights));
% Reject short scraps and partial pages before comparing full-length edges.
if max(abs(heights-height))>.08*height || min(widths)<4
    return
end
samples = cell(1,n);
faces = samples;
nearestSamples = samples;
neutral = true;
for k=1:n
    % Compare on a common row grid, preserving individual widths.
    width = round(widths(k));
    [x,y] = meshgrid(1:width,1:height);
    units(k) = units(k)*heights(k)/height;
    centers(k) = centers(k)-units(k)*complex(width+1,height+1)/2;
    z = centers(k)+units(k)*complex(x,y);
    [h,w] = size(masks{k});
    rows = max(1,min(h,round(imag(z))));
    cols = max(1,min(w,round(real(z))));
    rgb = reshape(tiles{k},[],3);
    sample = reshape(rgb(rows(:)+h*(cols(:)-1),:),height,width,3);
    nearestSamples{k} = sample;
    xq = max(1,min(w,real(z)));
    yq = max(1,min(h,imag(z)));
    % Preserve the nearest observation as complementary edge evidence.
    % Interpolating only foreground colors suppresses shifts in narrow
    % strokes caused by resampling the camera raster at arbitrary angles.
    coverage = interp2(double(masks{k}),xq,yq,'linear');
    minimumCoverage = .25;
    for channel=1:3
        value = interp2(tiles{k}(:,:,channel).*masks{k},xq,yq,'linear');
        current = sample(:,:,channel);
        use = coverage>minimumCoverage;
        current(use) = value(use)./coverage(use);
        sample(:,:,channel) = current;
    end
    chroma = max(sample,[],3)-min(sample,[],3);
    neutral = neutral && mean(chroma(:))<.025;
    samples{k} = sample;
    faces{k} = true(height,width);
end
% Lift the sampled edge matches back to the original rectified pixels.
if neutral
    % Bounding boxes include the outermost blurred pixel on either side.
    % Integrate the face area instead, or the bias accumulates on every join.
    % Keep a subpixel clearance on each face. On long chains, placing
    % the full area width between centers adds both trimmed rims at
    % every join. Share one rim between neighbors to limit that drift.
    rim = .15;
    densePage = n>=32;
    sharedRim = rim*double(densePage);
    spacing = zeros(1,n);
    for k=1:n
        face = masks{k};
        width = nnz(face)/heights(k);
        spacing(k) = (width-sharedRim)/abs(units(k));
        % Keep the camera mask intact. In the rectified layout, discard
        % partial edge pixels near the estimated paper boundary.
        % The remaining face must still be one connected fragment.
        ids = find(face);
        [row,col] = ind2sub(size(face),ids);
        lateral = real((complex(col,row)-centers(k))/units(k))-(round(widths(k))+1)/2;
        face(ids(abs(lateral)*abs(units(k))>width/2-rim)) = false;
        face = jigsaw_auto.assembly.connectedCut(face);
        if nnz(face)<64
            return
        end
        masks{k} = face;
    end
    links = jigsaw_auto.assembly.stripOrder(samples,spacing,nearestSamples);
else
    links = sortrows(jigsaw_auto.assembly.rasterContacts(samples,faces),3);
end
for k=1:size(links,1)
    i = links(k,1);
    j = links(k,2);
    spin = complex(links(k,4),links(k,5))*units(i)/units(j);
    shift = centers(i)+units(i)*complex(links(k,6),links(k,7))-spin*centers(j);
    links(k,4:7) = [real(spin) imag(spin) real(shift) imag(shift)];
end
result = jigsaw_auto.assembly.fragmentLayout(tiles,masks,links,zeros(0,2),zeros(0,2));
result.tilt = tilt;
end

function [center,unit,height,width] = stripAxis(mask)
[y,x] = find(mask);
z = complex(x,y);
% The argument of the second central moment is twice the principal angle.
unit = exp(.5i*angle(sum((z-mean(z)).^2)));
p = z*conj(unit);
lo = complex(min(real(p)),min(imag(p)));
hi = complex(max(real(p)),max(imag(p)));
center = unit*(hi+lo)/2;
height = real(hi-lo)+1;
width = imag(hi-lo)+1;
end

function tilt = equalLengths(ends)
% Compare projected endpoints in the normalized pinhole frame.
tilt = [0 0];
best = inf;
for step=[10 2 .4]
    [x,y] = meshgrid(-4:4);
    trials = tilt+step*[x(:) y(:)];
    for j=1:size(trials,1)
        degrees = norm(trials(j,:));
        if degrees>40
            continue
        end
        axis = complex(trials(j,1),trials(j,2))/max(eps,degrees);
        slope = degrees*pi/180;
        along = real(ends*conj(axis));
        flat = (ends+(1/cos(slope)-1)*along*axis)./(1+tan(slope)*along);
        lengths = abs(flat(:,2)-flat(:,1));
        error = mean(abs(lengths/median(lengths)-1));
        if error<best
            best = error;
            tilt = trials(j,:);
        end
    end
end
end
