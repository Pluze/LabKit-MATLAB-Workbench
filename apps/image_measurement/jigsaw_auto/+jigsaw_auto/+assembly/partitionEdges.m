function edge = partitionEdges(camera,observed,rgb)
% Replace the noisy convex envelope by a cyclic list of measured sides.
% Keep the original contours for the subsequent optical fit.
edge = [];
n = numel(camera.center);
vertices = cell(n,1);
scatter = cell(n,1);
previous = cell(n,1);
following = cell(n,1);
count = 0;
for k=1:n
    mask = observed.owner==k;
    ray = observed.ray(mask);
    vertex = envelope(ray,camera.pitch);
    if numel(vertex)<3
        return
    end
    [vertices{k},scatter{k}] = lines(vertex,ray,observed.normal(mask), ...
        observed.confidence(mask),camera.pitch);
    index = count+(1:numel(vertex)).';
    previous{k} = circshift(index,1,1);
    following{k} = circshift(index,-1,1);
    count = count+numel(index);
end
start = vertcat(vertices{:});
next = vertcat(following{:});
delta = start(next)-start;
% A side shorter than one sensor pixel has no observable direction.
if min(abs(delta))<1
    return
end
edge = struct('owner',repelem((1:n).',cellfun(@numel,vertices)), ...
    'next',next,'prev',vertcat(previous{:}),'rms',vertcat(scatter{:}), ...
    'mid',start+delta/2,'span',abs(delta)/camera.pitch,'unit',delta./abs(delta));
% Omit the endpoints and sample at three depths. The nearest two measure
% the printing. The deeper band estimates how fast it changes inward.
points = camera.mid+start+delta*linspace(.1,.9,14);
inward = 1i*edge.unit;
near = jigsaw_auto.assembly.samplePhoto(rgb,points+1.75*inward);
inner = jigsaw_auto.assembly.samplePhoto(rgb,points+3*inward);
deep = jigsaw_auto.assembly.samplePhoto(rgb,points+4.5*inward);
edge.level = (2*near+inner)/3;
edge.variation = mean((deep-near).^2,3);
end

function vertex = envelope(ray,pitch)
% The mean of the three most exposed samples is less sensitive to a
% single highlight than an extreme pixel. Sweep normals every four degrees
% to preserve cyclic order around the hull.
directions = exp(1i*(0:89)*pi/45);
[~,order] = sort(real((ray-mean(ray))./directions),1,'descend');
vertex = mean(ray(order(1:3,:)),1).';
vertex = vertex(abs(vertex-circshift(vertex,1,1))>1e-6);
% Remove cuts below the spatial resolution of a corner. On a large
% fragment tolerate a bevel of about one sixteenth of its usual width.
resolution = max(1.05,pitch/16);
while numel(vertex)>3
    first = circshift(vertex,1,1);
    chord = circshift(vertex,-1,1)-first;
    height = -imag((vertex-first).*conj(chord))./max(eps,abs(chord));
    [depth,index] = min(height);
    if depth>resolution
        break
    end
    vertex = vertex((1:numel(vertex))~=index);
end
end

function [vertex,rms] = lines(vertex,ray,normal,confidence,pitch)
% Robust orthogonal line fits share corner observations according to
% distance and normal agreement. Intersect adjacent lines after each fit.
for pass=0:3
    delta = circshift(vertex,-1,1)-vertex;
    width = abs(delta).';
    unit = delta.'./max(eps,width);
    center = vertex.'+delta.'/2;
    local = (ray-center).*conj(unit);
    overhang = max(0,abs(real(local))-width/2);
    gap = hypot(imag(local),overhang);
    cosine = real(1i*normal.*conj(unit));
    radius = max(1.15,.06*pitch/(1+.4*pass));
    support = (.25+confidence).*max(0,cosine).^2./(1+(gap/radius).^2+overhang.^2);
    distance = gap+.9*(1-cosine);
    weight = support.*exp(min(distance,[],2)-distance);
    weight = weight./max(eps,sum(weight,1));
    if pass==3
        rms = sqrt(sum(weight.*min(4,imag(local).^2),1)).';
        break
    end
    centroid = sum(local.*weight,1);
    moment = sum((local-centroid).^2.*weight,1);
    % The complex second moment has twice the principal direction.
    % Dampen the rotation of sides shorter than a quarter of a piece.
    turn = min(.2,max(-.2,angle(moment)/2)).*min(1,4*width/pitch);
    tangent = unit.*exp(1i*turn);
    point = center+unit.*centroid;
    before = circshift(tangent,1,2);
    sine = imag(tangent.*conj(before));
    offset = imag((point-circshift(point,1,2)).*conj(before));
    hit = (point-tangent.*(offset./max(eps,sine))).';
    valid = sine.'>0 & abs(hit-vertex)<.15*pitch;
    vertex(valid) = hit(valid);
end
end
