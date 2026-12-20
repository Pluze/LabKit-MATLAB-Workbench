function [L,unanchored]=fillLayout(L,A,B,border)
% Expand from observed neighbours. Rectangular assignments let each batch
% choose from every remaining piece without allocating a full square cost.
if nargin<4,border=[];end
grid=size(L);n=size(A,1)/4;unanchored=n-nnz(L);
if ~unanchored,return,end
step=[-1 0;0 1;1 0;0 -1];normA=sum(A.^2,2);
while nnz(L)<n
 unused=setdiff((1:n)',ceil(L(:)/4));h=numel(unused);
 holes=find(~L);[y,x]=ind2sub(grid,holes);nbr=zeros(numel(holes),4);outside=false(numel(holes),4);
 for d=1:4
  r=y+step(d,1);c=x+step(d,2);
  ok=r>0 & r<=grid(1) & c>0 & c<=grid(2);
  outside(:,d)=~ok;
  nbr(ok,d)=L(r(ok)+(c(ok)-1)*grid(1));
 end
 degree=sum(nbr>0,2);
 if ~any(degree)
  % No placement can be scored until a seed exists.
  L(holes(1))=4*unused(1)-3;continue
 end
 take=find(degree>0);
 if numel(take)>128
  [~,k]=maxk(degree(take),128);take=take(k);
 end
 states=4*(unused(:)-1)+(1:4);states=states(:);
 rows=numel(take);C=zeros(rows,4*h);
 for d=1:4
  s=nbr(take,d);ok=s>0;
  ix=4*floor((states-1)/4)+mod(states+d-2,4)+1;
  if any(ok)
   edge=4*floor((s(ok)-1)/4)+mod(s(ok)+d,4)+1;
   b=B(edge,:);
   C(ok,:)=C(ok,:)+max(0,sum(b.^2,2)+normA(ix)'-2*b*A(ix,:)');
  end
  if ~isempty(border)
   C=C+xor(outside(take,d),border(ix)');
  end
 end
 [cost,turn]=min(reshape(C,rows,h,4),[],3);
 pairs=jigsaw_auto.assembly.assignRows(cost);
 idx=sub2ind([rows h],pairs(:,1),pairs(:,2));
 L(holes(take(pairs(:,1))))=4*(unused(pairs(:,2))-1)+turn(idx);
end
end
