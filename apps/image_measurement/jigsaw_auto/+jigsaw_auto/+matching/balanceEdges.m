function [idx,cost]=balanceEdges(idx,cost)
% A physical edge can have only one partner. Project the sparse affinity
% toward symmetric unit row sums with a slack term for unmatched edges.
N=size(idx,1);rows=(1:N)';
spread=cost(:,1)/5;
z=(cost-cost(:,1))./max(eps,spread);
P=sparse(repmat(rows,size(idx,2),1),idx(:),exp(-z(:)),N,N);
[scale,P]=jigsaw_auto.matching.edgeCapacity(P);
q=full(P(rows+(idx-1)*N)).*scale.*scale(idx);
% Retain a directed path when a true neighbor missed the reverse shortlist.
score=q+.35*exp(-z);
[score,order]=sort(score,2,'descend');
idx=idx(rows+(order-1)*N);
cost=1+log(score(:,1)./max(realmin,score))/5;
end
