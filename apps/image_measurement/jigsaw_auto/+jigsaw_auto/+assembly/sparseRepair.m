function [L,moves]=sparseRepair(L,idx,cost,partner,allowDirected)
% Neighbor proposals restrict swaps to O(k*n) pairs. Rotations run on
% one checkerboard color at a time. Each accepted swap locks its incident
% seams for the remainder of the sweep.
n=numel(L);N=4*n;rows=(1:N)';moves=0;
if isvector(L),return,end
W=exp(-5*(cost./max(eps,cost(:,1))-1));
W(~isfinite(cost))=0;
G=sparse(repmat(rows,size(idx,2),1),idx(:),W(:),N,N);
Q=G+G'+sparse(rows,partner,double(partner(partner)==rows),N,N);
clear W G
[y,x]=ndgrid(1:size(L,1),1:size(L,2));step=[-1 0;0 1;1 0;0 -1];
nbr=zeros(n,4);parity=mod(y(:)+x(:),2);
for d=1:4
 r=y(:)+step(d,1);c=x(:)+step(d,2);
 ok=r>=1 & r<=size(L,1) & c>=1 & c<=size(L,2);
 nbr(ok,d)=r(ok)+(c(ok)-1)*size(L,1);
end
% Identify all four directed contacts around every initial unit square.
tl=L(1:end-1,1:end-1);tr=L(1:end-1,2:end);
br=L(2:end,2:end);bl=L(2:end,1:end-1);
left=[side(tl(:),1) side(tr(:),2) side(br(:),3) bl(:)];
right=[side(tr(:),3) br(:) side(bl(:),1) side(tl(:),2)];
links=left+N*(right-1);
affinity=reshape(full(Q(links(:))),size(links));
complete=all(affinity>0,2);
a=left(complete,:);b=right(complete,:);
% Each closed square adds one vote per seam in both directions.
P=sparse(a(:),b(:),ones(numel(a),1),N,N);
% Count each final directed choice once. Mutual choices contribute twice.
% Add these votes after loop detection so they cannot create new loops.
if nargin>=5 && allowDirected
 P=P+sparse(rows,partner,ones(N,1),N,N);
end
Q=Q+P+P';
% Sparse columns store consecutive sides of a piece together. Index each
% (piece, opposing edge) once and read all four rotations from one row.
[face,opposing,affinity]=find(Q);
piece=ceil(face/4);
first=find([true;diff(piece)~=0 | diff(opposing)~=0]);
if isempty(piece),first=[];end
count=numel(first);
lookup=sparse(piece(first),opposing(first),1:count,n,N);
group=zeros(size(piece));group(first)=1;group=cumsum(group);
values=zeros(count,4);
values(group+mod(face-1,4)*count)=affinity;
clear face opposing affinity piece first group P
dirty=true(n,1);cells=(1:n)';
rotation=zeros(n,4);
short=ceil(idx(:,1:min(3,size(idx,2)))/4);
slots=find(nbr);sourceCell=mod(slots-1,n)+1;
for sweep=1:8
  before=moves;
  position=zeros(n,1);position(ceil(L(:)/4))=1:n;
  edge=zeros(n,4);
  for d=1:4
   u=cells(nbr(cells,d)>0);v=L(nbr(u,d));
   edge(u,d)=side(v,d+1);
  end
  changed=false(n,1);
  % A rotation score depends only on the cell and its immediate neighbors.
  % Keep scores for both parities even when only one can rotate this sweep.
  u=find(dirty);
  rotation(u,:)=score(u,4*floor((L(u)-1)/4)+(1:4));
  [base,r]=max(rotation,[],2);
  current=rotation(cells+n*mod(L(:)-1,4));
  for z=0:1
   q=find(base>current+1e-8 & parity==z);
   if isempty(q),continue,end
   changed(q)=true;current(q)=base(q);
   L(q)=4*floor((L(q)-1)/4)+r(q);moves=moves+numel(q);
   for d=1:4
    u=cells(nbr(cells,d)>0);v=L(nbr(u,d));edge(u,d)=side(v,d+1);
   end
   break
  end
  around=nbr(changed,:);dirty(around(around>0))=true;
  dirty=dirty|changed;
  % Generate swaps from the updated orientations.
  % A rejected swap can improve only after a change at one endpoint
  % or its neighbors. Filter before building the unique pair list.
  proposal=short(edge(slots),:);
  target=reshape(position(proposal),size(proposal));
  [row,~,j]=find(target.*(dirty(sourceCell) | reshape(dirty(target),size(target))));
  i=sourceCell(row);
  ok=j~=i & ~any(nbr(i,:)==j,2);
  pairs=unique([min(i(ok),j(ok)) max(i(ok),j(ok))],'rows');
  i=pairs(:,1);j=pairs(:,2);
  % Same-parity rotations cannot disturb one another. Only their neighbors
  % need a fresh score before evaluating the swap proposals.
  base=current;
  u=unique(around(around>0));u=u(:);
  if ~isempty(u),base(u)=score(u,L(u));end
  [v,ri]=max(score(i,4*floor((L(j)-1)/4)+(1:4)),[],2);
  [w,rj]=max(score(j,4*floor((L(i)-1)/4)+(1:4)),[],2);
  gain=v+w-base(i)-base(j);good=find(gain>1e-8);
  [~,ord]=sort(gain(good),'descend');taken=false(n,1);
  for k=good(ord)'
   a=i(k);b=j(k);if taken(a)||taken(b),continue,end
   changed([a b])=true;
   block=nbr([a b],:);taken([a b])=true;taken(block(block>0))=true;
   L([a b])=4*floor((L([b a])-1)/4)+[ri(k) rj(k)];
   moves=moves+2;
  end
  dirty=changed;around=nbr(changed,:);dirty(around(around>0))=true;
  if before==moves,break,end
end
if nargin>=5 && allowDirected && n>=2048
 [L,extra]=jigsaw_auto.assembly.exchangePairs(L,nbr,partner,Q);
 moves=moves+extra;
end
 function S=score(where,states)
  S=zeros(size(states));if isempty(where),return,end
  if size(states,2)==4
   id=ceil(states(:,1)/4);
   for t=1:4
    opposite=edge(where,t);valid=opposite>0;
    if ~any(valid),continue,end
    blocks=full(lookup(id(valid)+n*(opposite(valid)-1)));
    keep=blocks>0;if ~any(keep),continue,end
    dest=find(valid);dest=dest(keep);
    S(dest,:)=S(dest,:)+values(blocks(keep),mod((0:3)+t-1,4)+1);
   end
  else
   for t=1:4
    opposite=edge(where,t);valid=opposite>0;
    if ~any(valid),continue,end
    currentFace=side(states(valid,:),t-1);
    S(valid,:)=S(valid,:)+full(Q(currentFace+N*(opposite(valid)-1)));
   end
  end
 end
end
function e=side(v,d)
e=v-mod(v-1,4)+mod(v-1+d,4);
end
