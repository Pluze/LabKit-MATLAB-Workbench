function mask = completeFaces(gray,mask)
% A partially hidden square has a size prior only when other, intact
% pieces independently support the same plane and pitch.
parts = jigsaw_auto.pixels.components(mask);
regions = parts.PixelIdxList;
regions = regions(cellfun(@numel,regions)>=64);
n = numel(regions);
if n<4
    return
end
[h,w] = size(mask);
origin = complex(w+1,h+1)/2;
points = cell(n,1);
center = zeros(n,1);
area = zeros(n,1);
agreement = zeros(n,1);
for k=1:n
    [y,x] = ind2sub([h w],regions{k});
    z = complex(x,y)-origin;
    points{k} = z(:);
    center(k) = mean(z);
    area(k) = numel(z);
    agreement(k) = overlap(z,area(k),sqrt(area(k)));
end
% Initial scale can vary by perspective. After perspective correction
% require at least half the observations to agree within one rim band
% (about a pixel per edge on a 24 px square).
scale = area.^(1/3);
intact = agreement>.78 & abs(scale/median(scale)-1)<1/6;
quorum = max(4,n/2);
if nnz(intact)<quorum
    return
end
[slope,shear] = jigsaw_auto.assembly.areaPlane(area(intact),center(intact),max(h,w));
for k=1:n
    z = points{k};
    gain = 1./(1+real(z*conj(slope)));
    points{k} = (z+shear*conj(z)).*gain;
    area(k) = sum((1-abs(shear)^2)*gain.^3);
end
pitch = sqrt(median(area(intact)));
% Two samples on each side of an edge need at least six interior pixels.
if pitch<12
    return
end
for k=1:n
    agreement(k) = overlap(points{k},area(k),pitch);
end
if nnz(agreement>5/6)<quorum
    return
end
% Treat a deficit as missing material only above twice the typical
% outline discrepancy and at least a quarter of the expected area.
% Do not turn a speck into a full face or join two different pieces.
missing = max(.25,2*(1-median(agreement)));
for k=1:n
    if area(k)<.2*pitch^2 || area(k)>=(1-missing)*pitch^2
        continue
    end
    [mid,axis] = locate(double(gray),points{k},pitch,slope,shear,origin);
    if isempty(mid)
        continue
    end
    sensor = jigsaw_auto.assembly.projectPhoto(mid,shear,slope)+origin;
    radius = ceil(1.2*pitch);
    x = max(1,round(real(sensor))-radius):min(w,round(real(sensor))+radius);
    y = max(1,round(imag(sensor))-radius):min(h,round(imag(sensor))+radius);
    q = x+1i*y.'-origin;
    face = ((q+shear*conj(q))./(1+real(q*conj(slope)))-mid)/axis;
    patch = max(abs(real(face)),abs(imag(face)))<pitch/2;
    previous = regions{k};
    mask(previous) = false;
    local = mask(y,x);
    border = jigsaw_auto.pixels.expand(patch,ones(3));
    if any(local(border)) || nnz(patch)<numel(previous)
        mask(previous) = true;
    else
        mask(y,x) = local | patch;
    end
end
end

function value = overlap(z,area,pitch)
% The fourth moment is invariant to the four equivalent square turns.
q = z-mean(z);
q = q/exp(.25i*angle(-mean(q.^4)));
distance = max(abs(real(q)),abs(imag(q)));
hit = area*mean(max(0,min(1,.5+pitch/2-distance)));
value = hit/(pitch^2+area-hit);
end

function [mid,axis] = locate(gray,z,pitch,slope,shear,origin)
% Try anchoring either visible end or the center on each axis. A three
% degree interval moves the corner of a 30 px face about one pixel.
turn = exp(1i*pi/60*(0:29)).';
z0 = mean(z);
probe = z(1:max(1,ceil(numel(z)/4096)):end);
local = (probe.'-z0)./turn;
x = anchors(real(local),pitch);
y = anchors(imag(local),pitch);
mid = z0+turn.*(x(:,[1 1 1 2 2 2 3 3 3])+1i*y(:,[1 2 3 1 2 3 1 2 3]));
mid = mid(:);
axis = repmat(turn,9,1);
% Charge a full lost edge when the proposal discards a twelfth of
% the measured area. Sample at most a few hundred pixels per proposal.
sample = z(1:max(1,floor(numel(z)/300)):end);
local = (sample.'-mid)./axis;
outside = max(abs(real(local)),abs(imag(local)))-pitch/2;
loss = mean(max(0,min(1,outside/2)),2);
normal = axis.*[1 -1 1i -1i];
point = repmat(mid,4,1)+normal(:)*pitch.*(.5+1i*linspace(-.42,.42,15));
rays = point(:)+repmat(normal(:),15,1)*[-3 -1 1 3];
sensor = jigsaw_auto.assembly.projectPhoto(rays,shear,slope)+origin;
intensity = interp2(gray,real(sensor),imag(sensor),'linear',0);
gradient = abs(diff(intensity,1,2));
% A shadow or printed stripe also has a steep gradient. Normalize by
% the variation on both sides, with ten byte levels for sensor noise.
vote = gradient(:,2)./(10+sum(gradient,2));
score = sum(reshape(vote,numel(mid),[]),2)/15-12*loss;
[best,index] = max(score);
axis = axis(index);
mid = mid(index);
% Require at least half an edge of clear support beyond lost area.
if best<=.5
    mid = [];
end
end

function values = anchors(v,pitch)
ends = sort(v,2);
trim = max(1,round(.008*size(v,2)));
lo = ends(:,trim);
hi = ends(:,end+1-trim);
values = [lo+(pitch-1)/2 (lo+hi)/2 hi-(pitch-1)/2];
end
