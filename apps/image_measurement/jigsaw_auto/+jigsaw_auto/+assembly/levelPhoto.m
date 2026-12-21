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
[support,spin] = jigsaw_auto.assembly.frameSupport(boundary,nnz(mask));
% Half a vote corresponds to ninety percent frame coverage.
if support<.5 || spin==1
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
