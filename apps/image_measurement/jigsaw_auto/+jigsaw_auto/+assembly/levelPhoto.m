function result = levelPhoto(result)
% Choose the closest horizontal frame only for a nearly full rectangle
% corroborated by at least one loop. An arbitrary outline has no "up".
n = numel(result.groups);
if numel(unique(result.groups))>1 || size(result.pairs,1)<n
    return
end
mask = result.labels>0;
[y,x] = find(jigsaw_auto.pixels.perimeter(mask));
boundary = complex(x,y);
best = inf;
% A rectangle repeats every quarter turn. One-degree samples bound
% quantization to half a degree without choosing a subject orientation.
for degrees=-45:44
    unit = exp(1i*degrees*pi/180);
    z = boundary*unit;
    area = (max(real(z))-min(real(z))+1)*(max(imag(z))-min(imag(z))+1);
    if area<best
        best = area;
        spin = unit;
    end
end
% Allow ten percent for ragged borders and small gaps between cuts.
minimumCoverage = .90;
if nnz(mask)<minimumCoverage*best || spin==1
    return
end
inside = cell(1,n);
for k=1:n
    [y,x] = find(result.masks{k});
    inside{k} = complex(x,y);
end
result.rotation = result.rotation*spin;
offset = result.shift*spin;
[result.image,result.labels,result.shift] = jigsaw_auto.assembly.paintFragments( ...
    result.tiles,result.masks,inside,result.rotation.*result.scale,offset,result.groups);
result.centers = result.centers*spin+(result.shift-offset);
end
