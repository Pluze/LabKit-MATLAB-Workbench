function [pixels,labels,shift] = paintFragments(images,masks,inside,rotation,shift,group)
% Sample source pixels once in the requested coordinate frame.
n = numel(images);
% Lay disconnected components side by side without inventing joins.
cursor=1;
top=1;
bottom=1;
span=inf;
if numel(unique(group))>16
    span=ceil(sqrt(2*sum(cellfun(@numel,inside))));
end
for id=unique(group)
    ids=find(group==id);
    [lo,hi]=boundsOf(ids,inside,rotation,shift);
    if cursor>1 && cursor+real(hi-lo)>span
        cursor=1;
        top=bottom+12;
    end
    shift(ids)=shift(ids)+cursor+1i*top-lo;
    cursor=cursor+real(hi-lo)+12;
    bottom=max(bottom,top+imag(hi-lo));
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
