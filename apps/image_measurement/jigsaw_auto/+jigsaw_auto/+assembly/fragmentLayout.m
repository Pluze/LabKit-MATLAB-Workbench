function result = fragmentLayout(images,masks,links,required,blocked)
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
    links,required,blocked,inside,masks,centers);
% Lay disconnected components side by side without inventing joins.
cursor=1;
for id=unique(group)
    ids=find(group==id);
    [lo,hi]=boundsOf(ids,inside,rotation,shift);
    shift(ids)=shift(ids)+cursor+1i-lo;
    cursor=cursor+real(hi-lo)+12;
end
[~,hi]=boundsOf(1:n,inside,rotation,shift);
dims=ceil([imag(hi) real(hi)]);
labels=zeros(dims,'uint32');pixels=ones([dims 3],'single');
for k=1:n
    [lo,hi]=boundsOf(k,inside,rotation,shift);
    [x,y]=meshgrid(max(1,floor(real(lo))):ceil(real(hi)),max(1,floor(imag(lo))):ceil(imag(hi)));
    z=(complex(x,y)-shift(k))/rotation(k);
    [take,src]=lookup(z,masks{k});
    dst=y(take)+dims(1)*(x(take)-1);
    labels(dst)=k;
    for c=0:2
        pixels(dst+c*numel(labels))=images{k}(src+c*numel(masks{k}));
    end
end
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

function [take,src]=lookup(z,mask)
x=round(real(z));y=round(imag(z));
take=find(x>=1 & x<=size(mask,2) & y>=1 & y<=size(mask,1));
src=y(take)+(x(take)-1)*size(mask,1);
keep=mask(src);take=take(keep);src=src(keep);
end

function [lo,hi]=boundsOf(ids,inside,rotation,shift)
x=inf;y=inf;u=-inf;v=-inf;
for k=ids
    z=inside{k}*rotation(k)+shift(k);
    x=min(x,min(real(z)));y=min(y,min(imag(z)));
    u=max(u,max(real(z)));v=max(v,max(imag(z)));
end
lo=complex(x,y);hi=complex(u,v);
end
