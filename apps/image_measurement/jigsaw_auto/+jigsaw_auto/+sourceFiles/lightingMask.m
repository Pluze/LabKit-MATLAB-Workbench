function mask = lightingMask(rgb,mask)
% A smooth change of illumination moves table colors along one RGB ray.
% Use the observed border to test that model before correcting shadows.
gray = mean(single(rgb),3);
if min(size(gray))<41
    return
end
rim = single(reshape(rgb([1:6 end-5:end],:,:),[],3));
base = median(rim,1);
direction = base/max(1,mean(base));
residual = single(rgb)-gray.*reshape(direction,1,1,3);
chroma = max(residual,[],3)-min(residual,[],3);
noise = 12; % Byte levels allowed for grain and compression on the rim.
border = chroma([1:6 end-5:end],:);
if median(border(:))>noise
    return
end
% Estimate the slow field over about a fifth of the frame. Refine locally
% using only pixels close to the substrate in both color and intensity.
resolution = 96;
small = jigsaw_auto.pixels.resize(gray,min(1,resolution/max(size(gray))),'bilinear');
field = jigsaw_auto.pixels.middle(small,[21 21],'symmetric');
field = jigsaw_auto.pixels.resize(field,size(gray),'bilinear');
radius = 20; % Enough clearance beyond a small piece to see the table.
average = @(x) movmean(movmean(x,2*radius+1,1),2*radius+1,2);
for pass=1:2
    weights = single(chroma<noise & abs(gray-field)<25);
    field = field+average((gray-field).*weights)./max(average(weights),.1);
end
% Shadows need stronger contrast than glare. Chroma carries independent
% evidence even when the face has the same brightness as the desk.
darkStep = 44;
brightStep = 38;
strength = max(chroma/(1.5*noise),max((field-gray)/darkStep,(gray-field)/brightStep));
candidate = strength>1;
% Restore vertical ink runs on pale, nearly monochrome pages. Require
% a substantial body before promoting a group of strokes to a strip.
if nnz(chroma>2*noise)<.005*numel(gray) && median(gray(:))>160
    candidate = jigsaw_auto.pixels.closeMask(field-gray>35,ones(15,3));
end
candidate = jigsaw_auto.pixels.closeMask(candidate,ones(3));
candidate = jigsaw_auto.pixels.retain(jigsaw_auto.pixels.fill(candidate,'holes'),128);
parts = jigsaw_auto.pixels.components(candidate);
for k=1:parts.NumObjects
    ids = parts.PixelIdxList{k};
    [y,x] = ind2sub(size(gray),ids);
    % Reject the table edge and unsupported fluctuations near threshold.
    if any(x==1 | x==size(gray,2) | y==1 | y==size(gray,1)) || max(strength(ids))<1.4
        candidate(ids) = false;
    end
end
% A smoother silhouette alone cannot justify widening every piece.
% Change segmentation only to resolve a split or a bridge.
original = jigsaw_auto.pixels.components(mask);
proposed = jigsaw_auto.pixels.components(candidate);
if proposed.NumObjects~=original.NumObjects && coherence(proposed,size(gray))>coherence(original,size(gray))
    mask = candidate;
end
end

function value = coherence(parts,frame)
% A filled rectangle has area 12 times the product of its principal
% standard deviations. Bridges inflate the spread, debris splits area.
value = 0;
if parts.NumObjects<3
    return
end
areas = cellfun(@numel,parts.PixelIdxList);
fill = zeros(size(areas));
for k=1:numel(areas)
    [y,x] = ind2sub(frame,parts.PixelIdxList{k});
    coords = [x-mean(x) y-mean(y)];
    moment = (coords'*coords)/areas(k);
    spread = moment(1,1)*moment(2,2)-moment(1,2)^2;
    fill(k) = min(1,areas(k)/(12*sqrt(max(eps,spread))));
end
typical = median(areas);
value = mean(fill)*mean(min(areas,typical)./max(areas,typical));
end
