function [partner,margin,splits]=relink(partner,margin,candidates,cost,rounds,allowDirected)
if nargin<6,allowDirected=false;end
if nargin<5,rounds=1;end
% Tentative mutual links are split when an alternative closes stronger
% oriented four-piece loops. Score both possible sides of each seam.
N=numel(partner);i=(1:N)';old=partner;
if N<16,splits=0;return,end
weight=exp(-5*(cost./max(cost(:,1),eps)-1));
weight(~isfinite(cost))=0;
belief=weight;u=zeros(N,1);
for pass=1:rounds
M=sparse(repmat(i,size(cost,2),1),candidates(:),belief(:),N,N);
if allowDirected
 % A missing reverse candidate can still support a three-step path.
 % Keep single-sided evidence only at half the best affinity or above.
 M=(M+M')/2;
 M=spfun(@(x)x.*(x>=.25),M);
else
 M=sqrt(M.*M');
end
M=spdiags(1./max(1,sum(M,2)),0,N,N)*M;
support=zeros(size(cost));
for d=[1 -1]
 t=i+mod(i-1+d,4)-mod(i-1,4);
 Q=M(t,:);paths=Q*Q*Q;
 u(t)=i;target=reshape(u(candidates),size(candidates));
 support=support+full(paths(i+(target-1)*N));
end
score=weight.*(.01+support);
if pass<rounds
 belief=score./max(max(score,[],2),eps);
end
end
if allowDirected
 % Discount targets contested by several high-scoring neighbors.
 capacity=jigsaw_auto.matching.edgeCapacity(sparse(repmat(i,size(cost,2),1),candidates(:),score(:),N,N));
 score=score.*capacity(candidates);
end
[v,o]=maxk(score,2,2);
replace=v(:,1)>0 & margin>=0 & margin<1;
idx=i+(o(:,1)-1)*N;
partner(replace)=candidates(idx(replace));
confidence=1-v(:,2)./max(v(:,1),eps);
margin(replace)=confidence(replace);
% Rank supported seams before isolated pairs in the rigid merge queue.
mask=margin>=0;
margin(mask)=margin(mask)+support(idx(mask));
splits=nnz(old(old)==i & i<old & (partner~=old|partner(old)~=i) & margin>=0 & margin(old)>=0);
end
