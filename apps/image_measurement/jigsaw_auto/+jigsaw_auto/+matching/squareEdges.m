function [idx,cost,A,B]=squareEdges(F,inner,k)
% Edge colors and normal derivatives in the outward direction.
N=size(F,1);p=size(F,2);grad=F-inner;
A=reshape(F,N,[]);B=reshape(flip(F,2),N,[]);
% A half-step extrapolation supplies a second set of candidates.
mid=F+.5*grad;
X=reshape(mid,N,[]);Y=reshape(flip(mid,2),N,[]);
m=min(32,N-4);idx=zeros(N,2*m);
for t=1:2
 if t==1,U=A;V=B;else,U=X;V=Y;end
 b=sum(V.^2,2)';
 for first=1:128:N
  q=first:min(N,first+127);
  d=sum(U(q,:).^2,2)+b-2*U(q,:)*V';
  d(ceil(q(:)/4)==ceil((1:N)/4))=inf;
  [~,idx(q,(t-1)*m+(1:m))]=mink(d,m,2);
 end
end
idx=sort(idx,2);
% Compact the union before evaluating expensive color residuals.
duplicate=[false(N,1) diff(idx,1,2)==0];
idx(duplicate)=N+1;
idx=sort(idx,2);idx=idx(:,1:max(sum(~duplicate,2)));
% Regularized local covariance includes cross-channel correlations.
mu=mean(grad,2);centered=permute(grad-mu,[3 2 1]);
covar=pagemtimes(centered,'none',centered,'transpose')/p;
Q=pageinv(covar+eye(3)*(2/255)^2);
Q=permute(Q,[3 1 2]);cost=inf(size(idx));
for j=1:size(idx,2)
 a=find(idx(:,j)<=N);b=idx(a,j);
 residual=flip(F(b,:,:),2)-F(a,:,:);
 forward=residual-mu(a,:,:);reverse=residual+mu(b,:,:);
 d=quadratic(forward,Q(a,:,:))+quadratic(reverse,Q(b,:,:));
 color=mean(sqrt(abs(residual)),[2 3]).^4;
 cost(a,j)=sqrt((d+1e-6).*(color+1e-9));
end

[cost,o]=mink(cost,k,2);idx=idx((1:N)'+N*(o-1));
end
function d=quadratic(V,Q)
d=zeros(size(V,1),1);
for i=1:3
 d=d+Q(:,i,i).*sum(V(:,:,i).^2,2);
 for j=1:i-1
  d=d+2*Q(:,i,j).*sum(V(:,:,i).*V(:,:,j),2);
 end
end
d=max(0,d);
end
