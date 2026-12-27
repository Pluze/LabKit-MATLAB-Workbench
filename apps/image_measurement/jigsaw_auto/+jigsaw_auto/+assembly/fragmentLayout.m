function result = fragmentLayout(images,masks,links,required,blocked,optimize,polish)
if nargin<7, polish=false; end
if nargin<6, optimize=true; end
% Fit the same measured contacts under edited constraints without re-matching.
n = numel(images);
inside = cell(1,n);
centers = zeros(1,n);
for k=1:n
    [y,x] = find(masks{k});
    inside{k} = complex(x,y);
    centers(k) = mean(inside{k});
end
[rotation,shift,group,edges,residual] = jigsaw_auto.assembly.fitFragments( ...
    links,required,blocked,inside,masks,centers,optimize,polish,images);
[pixels,labels,shift] = jigsaw_auto.assembly.paintFragments(images,masks,inside,rotation,shift,group);
result=struct('image',pixels,'labels',labels,'board',[],'foreground',[], ...
    'cost',edges(:,3),'matrix',[],'groups',group,'pairs',edges(:,1:2), ...
    'rotation',rotation./abs(rotation),'scale',abs(rotation),'shift',shift);
result.turns = 0;
result.tiles = images;
result.masks = masks;
result.candidates = links;
result.required = required;
result.blocked = blocked;
result.residual = residual;
result.centers = centers.*rotation+shift;
result.reciprocal = false(size(result.cost));
end
