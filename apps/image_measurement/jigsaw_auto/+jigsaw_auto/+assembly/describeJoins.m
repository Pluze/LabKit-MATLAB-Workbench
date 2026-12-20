function result=describeJoins(result)
% Enumerate actual occupied contacts, preserving the original clockwise edge IDs.
L=result.board;
cells=reshape(1:numel(L),size(L));
a=cells(:,1:end-1);
b=cells(1:end-1,:);
joins=[a(:) a(:)+size(L,1); b(:) b(:)+1];
offset=[ones(numel(a),1);2*ones(numel(b),1)];
valid=L(joins(:,1))>0 & L(joins(:,2))>0;
joins=joins(valid,:);
poses=reshape(L(joins),[],2);
offset=offset(valid);
edges=poses+mod(poses-1+[offset offset+2],4)-mod(poses-1,4);
result.pairs=ceil(poses/4);
result.joins=joins;
result.edges=edges;
D=result.matrix;
result.cost=nan(size(joins,1),1);
result.reciprocal=false(size(result.cost));
if isempty(D),return,end
result.cost=D(sub2ind(size(D),edges(:,1),edges(:,2)));
% Count strictly cheaper alternatives in each direction. A tied first
% choice is ambiguous, even if the minimum happens to use this partner.
result.ranks=zeros(size(edges));
uniqueBest=true(size(result.cost));
for side=1:2
    for k=1:size(edges,1)
        costs=D(edges(k,side),:);
        chosen=costs(edges(k,3-side));
        result.ranks(k,side)=1+nnz(costs<chosen);
        uniqueBest(k)=uniqueBest(k) && nnz(costs<=chosen)==1;
    end
end
result.reciprocal=uniqueBest;
end
