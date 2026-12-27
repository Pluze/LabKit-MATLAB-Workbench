function out=resize(a,target,method)
% Pixel-center mapping with antialiasing and symmetric boundary extension.
if nargin<3,method='bicubic';end
dims=size(a,[1 2]);
if isscalar(target)
    scale=[target target]; target=ceil(dims.*scale);
else
    scale=target./dims;
end
out=double(a);
for dim=1:2
    n=dims(dim); f=scale(dim);
    x=((1:target(dim))'-.5)/f+.5;
    if strcmp(method,'nearest')
        idx=round(x); weights=ones(size(x));
    else
        filterScale=min(1,f);
        radius=ceil(2/filterScale);
        idx=floor(x)+(-radius:radius);
        t=abs((idx-x)*filterScale);
        if strcmp(method,'bilinear')
            weights=max(0,1-t);
        else
            weights=(t<=1).*(1.5*t.^3-2.5*t.^2+1)+(t>1&t<=2).*(-.5*t.^3+2.5*t.^2-4*t+2);
        end
        weights=weights./sum(weights,2);
    end
    idx=mod(idx-1,2*n)+1;
    idx=min(idx,2*n+1-idx);
    rows=repmat((1:numel(x))',1,size(idx,2));
    op=sparse(rows(:),idx(:),weights(:),numel(x),n);
    out=permute(reshape(op*reshape(out,n,[]),numel(x),size(out,2),size(out,3)),[2 1 3]);
    % Snap byte samples at a half level before casting. Coordinate
    % roundoff can otherwise change the rounded value by one level.
    if isa(a,"uint8")
        out = floor(out+.5+n*eps(256));
    end
    out=double(cast(out,'like',a));
end
out=cast(out,'like',a);
end
