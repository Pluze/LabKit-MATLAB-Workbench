function [idx,cost]=refineSeams(A,B,idx,p,robust)
% Fit the minimum of the local squared error at fractional tangent shifts.
% On large sheets, rank the proposed shifts by absolute residuals.
% A single contaminated sample then has less influence on the ranking.
if nargin<5,robust=false;end
N=size(A,1);k=size(idx,2);cost=zeros(N,k);
cols=reshape(1:4*p,p,4);center=reshape(cols(2:p-1,:),1,[]);
aa=A(:,center);bb=B(:,center);
for j=1:k
 b=idx(:,j);r=aa-bb(b,:);
 z=sum(r.^2,2);if robust,v=sum(abs(r),2);else,v=z;end
 for shift=[-1 1]
  step=B(b,center+shift)-bb(b,:);
  g=sum(r.*step,2);h=sum(step.^2,2)+.08*z;
  t=max(0,min(1,g./max(eps,h)));
  if robust
   v=min(v,sum(abs(r-t.*step),2));
  else
   v=min(v,z+t.*(t.*h-2*g));
  end
 end
 % Preserve squared distance units for the affinity ratios.
 if robust,v=v.^2/numel(center);end
 cost(:,j)=max(0,v);
end
[cost,order]=sort(cost,2);
idx=idx((1:N)'+N*(order-1));
end
