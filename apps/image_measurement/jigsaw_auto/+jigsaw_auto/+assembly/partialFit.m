function [cells,keep,angle]=partialFit(L,z)
% After exact packing fails, retry only the pieces colliding with occupied cells.
cells=[];keep=[];angle=0;grid=size(L);n=size(z,1);
limit=floor(sqrt(n));best=limit+1;
% Bound temporary storage for tall groups.
batch=max(1,min(256,floor(2^18/n)));
for r=0:3
 if r>0,z=[-z(:,2) z(:,1)];end
 f=z-min(z);span=grid-max(f);
 if any(span<1),continue,end
 offsets=f(:,1)+grid(1)*f(:,2);
 starts=(1:span(1))'+(0:span(2)-1)*grid(1);
 for first=1:batch:numel(starts)
  loc=offsets+reshape(starts(first:min(first+batch-1,end)),1,[]);
  [hits,k]=min(sum(L(loc)>0,1));
  if hits<best
   best=hits;cells=loc(:,k);angle=r;
   if best==0,break,end
  end
 end
 if best==0,break,end
end
if ~isempty(cells),keep=L(cells)==0;cells=cells(keep);end
end
