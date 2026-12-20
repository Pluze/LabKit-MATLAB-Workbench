function [L,moves]=exchangePairs(L,nbr,partner,Q)
% Move an intact pair to satisfy an unrealized directed seam.
% Apply the inverse rigid transform to the displaced pair.
moves=0;n=numel(L);N=4*n;
partner=partner(:);
pos=zeros(n,1);pos(ceil(L(:)/4))=(1:n)';
edges=side(L(:),0:3);mate=partner(edges);
opposite=side(L(max(1,nbr)),[2 3 0 1]);
% Either endpoint can identify an intact pair. A single directed
% proposal still needs corroboration from another exposed edge.
linked=nbr>0 & (mate==opposite | partner(opposite)==edges);
[from,dir]=find(mate~=edges & (nbr==0 | mate~=opposite) & any(linked,2));
if isempty(from),return,end
b=mate(from+n*(dir-1));target=pos(ceil(b/4));
back=mod(b-L(target),4);
to=nbr(target+n*back);
turn=mod(dir-1-back-2,4);
[ix,d]=find(linked(from,:));ix=ix(:);d=d(:);
src=from(ix);dst=to(ix);turn=turn(ix);
other=nbr(src+n*(d-1));endCell=nbr(max(1,dst)+n*mod(d-1-turn,4));
% Reject overlap and contact between the two exchanged regions.
ok=dst>0 & endCell>0;
for x=[src other]
 ok=ok & x~=dst & x~=endCell & ~any(nbr(x,:)==dst | nbr(x,:)==endCell,2);
end
slots=[src(ok) other(ok) dst(ok) endCell(ok)];
if isempty(slots),return,end
states=L(slots);delta=turn(ok);
trial=side(states(:,[3 4 1 2]),[-delta -delta delta delta]);
% Both internal contacts are invariant. Score only the exposed sides.
inside=slots(:,[2 1 4 3]);
valid=nbr(slots(:),:)>0 & nbr(slots(:),:)~=inside(:);
adj=opposite(slots(:),:);
new=side(trial(:),0:3);
votes=sum(reshape(valid & partner(new)==adj,[],16),2);
% Skip sparse lookups for proposals without a second vote.
keep=votes>=2;
if ~any(keep),return,end
slots=slots(keep,:);trial=trial(keep,:);
rows=repmat(keep,4,1);
valid=valid(rows,:);adj=adj(rows,:);new=new(rows,:);
states=states(keep,:);old=side(states(:),0:3);
diffs=zeros(size(valid));offset=N*(adj(valid)-1);
diffs(valid)=full(Q(new(valid)+offset)-Q(old(valid)+offset));
gain=sum(reshape(diffs,[],16),2);
pass=find(gain>1e-8);[~,order]=sort(gain(pass),'descend');
taken=false(n,1);
for k=pass(order)'
 s=slots(k,:);if any(taken(s)),continue,end
 L(s)=trial(k,:);taken(s)=true;block=nbr(s,:);taken(block(block>0))=true;
 moves=moves+4;
end
end
function e=side(v,d)
e=v-mod(v-1,4)+mod(v-1+d,4);
end
