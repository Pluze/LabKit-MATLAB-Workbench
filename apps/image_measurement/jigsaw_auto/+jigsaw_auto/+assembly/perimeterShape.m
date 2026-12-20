function shape=perimeterShape(profile,shapes)
% Infer a rectangular frame from noisy flat-edge scores.
shape=[];
scale=median(profile(:));
count=nnz(profile<scale/3);
n=numel(profile)/4;
lengths=2*sum(shapes,2);
possible=prod(shapes,2)==n;
if count<4 || ~any(possible),return,end
% Inspect a sampling-width neighborhood for undercounted borders.
limit=min(numel(profile)-1,count+floor(sqrt(count)));
[a,ix]=mink(profile(:),limit+1);
q=a(round(count*[.25 .75]));
trimmed=nnz(a(1:count)<=q(2)+1.5*(q(2)-q(1)));
% A separated population just beyond the threshold can contain missed flats.
extra=find(possible & lengths>count & lengths<=limit & min(shapes,[],2)>=2);
for k=extra'
 c=lengths(k);
 if a(c)<scale/2 && a(c+1)>=scale/2 && a(c+1)-a(c)>q(2)-q(1) && frameErrors(ix,c,n)==0
  shape=shapes(k,:);return
 end
end
valid=find(possible & lengths==count);
if isscalar(valid)
 % A weak tail can coincide with the perimeter of another factor pair.
 if min(shapes(valid,:))==1 || a(count+1)>=scale/2 || ...
    frameErrors(ix,count,n)==0 || ~any(possible & abs(lengths-trimmed)<count-trimmed)
  shape=shapes(valid,:);
  return
 end
end
choices=find(possible & lengths<count & min(shapes,[],2)>=2);
best=0;
for k=choices'
 c=lengths(k);
 gap=a(c+1)-a(c);
 if gap<=best || gap<=a(floor(3*c/4))-a(floor(c/4)),continue,end
 if frameErrors(ix,c,n)>0,continue,end
 best=gap;shape=shapes(k,:);
end
if best>0 || ~isempty(valid),return,end
% Require a unique nearest perimeter and at most one corner discrepancy.
dist=abs(lengths-trimmed);
k=find(possible & dist==min(dist(possible)));
if isscalar(k) && lengths(k)<count && min(shapes(k,:))>=2 && ...
   dist(k)<=sqrt(count) && frameErrors(ix,lengths(k),n)<=1 && a(lengths(k)+1)>a(lengths(k))
 shape=shapes(k,:);
end
% Recover a small deficit only with a physically valid corner pattern.
nearestError=min(dist(possible));
k=extra;
if ~isempty(k)
 [c,j]=min(lengths(k));
 if (isempty(shape) || c-count<nearestError) && a(c)<scale/2 && a(c+1)>a(c) && frameErrors(ix,c,n)==0
  shape=shapes(k(j),:);return
 end
end

end

function errors=frameErrors(ix,c,n)
on=false(4,n);on(ix(1:c))=true;
errors=abs(nnz(on & on([2 3 4 1],:))-4)+2*nnz(on(1:2,:) & on(3:4,:));
end
