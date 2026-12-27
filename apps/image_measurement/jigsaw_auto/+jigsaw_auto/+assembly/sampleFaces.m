function faces = sampleFaces(rgb,desk,model)
% A calibrated crop is sampled in two coordinate systems. Compute
% matching costs under the estimated desk light, then preserve the
% original photographed colors in the tiles and in the assembled image.
center = model.center;
axis = model.axis;
n = numel(center);
mid = model.mid;
span = max(size(rgb,[1 2]));
shear = model.shear;
slope = model.slope;
pitch = model.dims;
heading = slope/max(eps,abs(slope));
width = pitch/abs(1-shear*conj(heading)^2);
if isscalar(pitch)
    width = round(width);
end
normal = reshape((axis.*[1 1i -1 -1i]).',[],1);
positions = center(ceil((1:4*n)'/4));
[corrected,spread] = jigsaw_auto.assembly.deskLight(rgb,desk);
distance = inf(4*n);
stems = [];
% Long and short edges cannot be interchanged. Preserve the physical
% spacing of the samples instead of stretching every side to one length.
for k=1:numel(pitch)
    sides = (k:numel(pitch):4*n).';
    opposite = numel(pitch)+1-k;
    count = round(width(opposite));
    along = ((2:count-1)-.5)/count-.5;
    outer = positions(sides)+normal(sides).*(pitch(k)/2-1+1i*pitch(opposite)*along);
    inner = outer-normal(sides);
    measure = [outer;inner;inner-normal(sides);inner-2*normal(sides)];
    sensor = jigsaw_auto.assembly.projectPhoto(measure,shear,slope)+mid;
    bands = jigsaw_auto.assembly.samplePhoto(corrected,sensor);
    measured = [];
    if isscalar(width) && count>=16 && mean(max(bands,[],3)-min(bands,[],3),"all")<.05
        count = min(width,96);
        step = pitch*(((1:count)-.5)/count-.5);
        squares = zeros(count,count,n);
        for j=1:n
            local = center(j)+axis(j)*(step+1i*step.');
            source = jigsaw_auto.assembly.projectPhoto(local,shear,slope)+mid;
            squares(:,:,j) = mean(jigsaw_auto.assembly.samplePhoto(corrected,source),3);
        end
        [measured,stems] = jigsaw_auto.assembly.paperCosts(squares);
    end
    if isempty(measured)
        measured = jigsaw_auto.assembly.seamCosts(bands,spread);
    end
    distance(sides,sides) = measured;
end
piece = ceil((1:4*n)/4);
distance(piece==piece.') = inf;
extent = ceil(hypot(width(1),width(end))/2)-.5*mod(round(width(1))+1,2);
tiles = cell(1,n);
masks = cell(1,n);
grid = -extent:extent;
z = grid+1i*grid.';
for k=1:n
    local = z/axis(k);
    masks{k} = abs(real(local))<width(1)/2 & abs(imag(local))<width(end)/2;
    limit = width/2-1;
    local = complex(max(-limit(1),min(limit(1),real(local))), ...
        max(-limit(end),min(limit(end),imag(local))));
    point = center(k)+axis(k)*local*pitch(1)/width(1);
    source = jigsaw_auto.assembly.projectPhoto(point,shear,slope)+mid;
    tiles{k} = jigsaw_auto.assembly.samplePhoto(rgb,source);
end
tilt = atan(abs(slope)*span)*180/pi*[real(heading) imag(heading)];
faces = struct('tiles',{tiles},'masks',{masks},'faceAxis',axis, ...
    'width',width,'matrix',distance,'tilt',tilt);
if ~isempty(stems)
    faces.stems = stems;
end
end
