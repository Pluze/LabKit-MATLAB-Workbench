function [L,stats]=globalReview(L,idx,cost,mate,A,B,G,D)
% Compare competing frame cuts and a contextual rematch on frozen evidence.
if nargin<8,D=[];end
N=numel(mate);released=false(N,1);n=numel(L);original=L;
stats=struct('trials',0,'accepted',0,'reopened',0,'moved',0,'seconds',0);
timer=tic;
for axis=1:2
 % Transpose cell coordinates only. The physical edge directions stay fixed.
 M=L;if axis==2,M=M';end
 h=size(M,1);d=3-axis;
 a=face(M,d);b=face(M,d+2);
 old=a(1:end-1,:);other=b(2:end,:);
 votes=reshape(mate(old),size(old))==other & reshape(mate(other),size(other))==old;
 if all(votes(:)),continue,end
 % Bounded strip beam. Reordering changes at most three cross-sections.
 strength=sum(votes+full(G(old+N*(other-1))),2);
 [~,weak]=mink(strength,min(h-1,10));
 cuts=sort([0;weak;h]);
 pairs=nchoosek(cuts,3);
 i=pairs(:,1);j=pairs(:,2);k=pairs(:,3);
 gain=zeros(size(i));delta=gain;
 for edge=1:3
  left=[i k j];right=[j+1 i+1 k+1];
  before=pairs(:,edge);valid=before>0 & before<h;
  gain(valid)=gain(valid)-strength(before(valid));
  delta(valid)=delta(valid)-sum(votes(before(valid),:),2);
  valid=left(:,edge)>0 & right(:,edge)<=h;
  x=a(left(valid,edge),:);y=b(right(valid,edge),:);
  links=reshape(mate(x),size(x))==y & reshape(mate(y),size(y))==x;
  gain(valid)=gain(valid)+sum(links+full(G(x+N*(y-1))),2);
  delta(valid)=delta(valid)+sum(links,2);
 end
 stats.trials=stats.trials+numel(i);
 [~,rank]=sort(gain,'descend');
 rank=rank(delta(rank)>=0 & gain(rank)>delta(rank)+1e-9);
 for q=reshape(rank(1:min(4,end)),1,[])
  order=[1:i(q) j(q)+1:k(q) i(q)+1:j(q) k(q)+1:h];
  changed=find(diff(order)~=1);
  removed=setdiff(1:h-1,order(diff(order)==1));
  if energy(a(order(changed),:),b(order(changed+1),:),A,B)<energy(old(removed,:),other(removed,:),A,B)
   M=M(order,:);stats.accepted=stats.accepted+1;break
  end
 end
 if axis==2,L=M';else,L=M;end
end
% Feed unresolved contacts back into edge ranking. For each alternative,
% ask whether its two parallel neighbors also support the same rigid pose.
[u,v]=contacts(L);
linked=mate(u)==v & mate(v)==u;
if any(~linked)
 neighbor=zeros(N,1);neighbor(u)=v;neighbor(v)=u;
 contested=unique([u(~linked);v(~linked)]);
 c=idx(contested,:);s=zeros(size(c));
 for turn=[-1 1]
  l=neighbor(face(contested,turn));r=neighbor(face(c,-turn));
  ok=l>0 & r>0;
  x=face(max(1,l),turn);y=face(max(1,r),-turn);
  s=s+ok.*full(G(x+N*(y-1)));
 end
 [best,k]=max(s,[],2);take=k~=1 & best>s(:,1);
 row=contested(take);col=k(take);
 stats.reopened=numel(row);
 if ~isempty(row)
  % Reopen disputed matches only. The original graph remains the judge.
  sel=row+N*(col-1);alt=mate;alt(row)=idx(sel);
  tmp=idx(row);idx(row)=idx(sel);idx(sel)=tmp;
  [trial,moves]=jigsaw_auto.assembly.sparseRepair(L,idx,cost,alt,false);
  stats.trials=stats.trials+1;
  if moves>0
   [x,y]=contacts(trial);changed=x~=u | y~=v;
   % A permutation cycle must stay together. Join adjacent changed cells
   % so no cross-region seam is scored twice or altered by another move.
   positions=reshape(1:n,size(L));pos=zeros(n,1);
   pos(ceil(L(:)/4))=1:n;src=pos(ceil(trial(:)/4));
   p=positions(1:end-1,:);q=positions(:,1:end-1);
   left=[p(:);q(:)];right=left+[ones(numel(p),1);size(L,1)*ones(numel(q),1)];
   dirty=trial(:)~=L(:);touch=dirty(left)&dirty(right);
   adj=sparse([positions(:);left(touch)],[src;right(touch)],1,n,n);
   [order,~,bounds]=dmperm(adj+adj'+speye(n));
   group=zeros(n,1);group(order)=repelem(1:numel(bounds)-1,diff(bounds));
   cells=accumarray(group,double(dirty));
   t=find(changed);g=group(left(t));pick=~dirty(left(t));g(pick)=group(right(t(pick)));
   tally=@(z)accumarray(g,double(z),size(cells));
   new=mate(x(t))==y(t) & mate(y(t))==x(t);
   gain=tally(full(G(x(t)+N*(y(t)-1)))-full(G(u(t)+N*(v(t)-1))));
   err=zeros(size(t));
   for first=1:512:numel(t)
    r=first:min(first+511,numel(t));z=t(r);
    err(r)=sum((A(u(z),:)-B(v(z),:)).^2,2)-sum((A(x(z),:)-B(y(z),:)).^2,2);
   end
   % Require multiple new witnesses and protect existing reciprocal links.
   ok=cells>0 & tally(linked(t))==0 & tally(new)>=2*cells & gain>0 & tally(err)>0;
   if ~isempty(D)
    % Reopen even mutual edges only if both held-out bands independently
    % favor the new component and the surrounding graph adds support.
    oldLoss=jigsaw_auto.matching.interiorLoss(D,u(t),v(t));newLoss=jigsaw_auto.matching.interiorLoss(D,x(t),y(t));
    agree=all(oldLoss>newLoss,3);
    evidence=tally(agree)>tally(ones(size(t)))/2;
    for depth=1:2
     evidence=evidence & tally(oldLoss(:,:,depth)-newLoss(:,:,depth))>0;
    end
    override=evidence & tally(new)>tally(linked(t)) & gain>0 & tally(err)>0;
    free=override(g) & linked(t);
    released(u(t(free)))=true;released(v(t(free)))=true;
    ok=ok | override;
   end
   if any(ok)
    use=ok(group);L(use)=trial(use);stats.accepted=stats.accepted+1;
   end
  end
 end
end
% A periodic strip can win on aggregate while severing confirmed joins.
% Reject the whole hypothesis if it breaks any previously realized pair.
stats.vetoed=false;stats.released=0;
if stats.accepted>0
 [u,v]=contacts(original);[x,y]=contacts(L);
 fixed=mate(u)==v & mate(v)==u;
 realized=zeros(N,1);realized(x)=y;realized(y)=x;
 broken=fixed & realized(u)~=v;
 stats.released=nnz(broken);
 if any(broken & ~released(u))
  stats.vetoed=true;stats.released=0;L=original;stats.accepted=0;
 end
end
stats.moved=nnz(original~=L);stats.seconds=toc(timer);
end
function [u,v]=contacts(L)
a=L(1:end-1,:);b=L(:,1:end-1);c=L(2:end,:);d=L(:,2:end);
u=[face(a(:),2);face(b(:),1)];v=[c(:);face(d(:),3)];
end
function x=face(x,d)
x=x-mod(x-1,4)+mod(x-1+d,4);
end
function e=energy(x,y,A,B)
e=0;
for a=1:512:numel(x)
 q=a:min(a+511,numel(x));e=e+sum((A(x(q),:)-B(y(q),:)).^2,'all');
end
end
