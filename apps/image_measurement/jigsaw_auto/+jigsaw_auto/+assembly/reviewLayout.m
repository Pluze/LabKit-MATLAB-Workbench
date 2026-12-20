function [L,report]=reviewLayout(L,idx,cost,mate,A,B,reserve,images,masks)
% Reconsider weak joins using translations supported by distinct contacts.
% Preserve the perimeter and every piece ID. Only boundary seams can change.
report=struct('passes',0,'proposed',0,'accepted',0,'moved',0,'rejected',0,...
 'ambiguous',0,'conflicts',0,'gain',0);
[h,w]=size(L);n=numel(L);N=4*n;
if min(h,w)<3 || any(L(:)==0),return,end
if nargin<7,reserve=[];end
rows=(1:N)';
% Normalize ambiguity per physical edge. Tied choices carry little weight.
k=size(idx,2);c=double(cost(:,1:k));idx=double(idx(:,1:k));
c(~isfinite(c))=inf;scale=max(eps,abs(c(:,1)));
p=exp(-max(0,(c-c(:,1))./scale));p(~isfinite(c))=0;
p=p./max(eps,sum(p,2));
confidence=max(0,1+sum(p.*log(max(eps,p)),2)/log(max(2,k)));
confidence(~any(p,2) | c(:,1)==c(:,end))=0;
report.ambiguous=nnz(confidence<.5);
invalid=p==0;source=repmat(rows,1,k);idx(invalid)=source(invalid);
G=sparse(repmat(rows,k,1),idx(:),reshape(p.*confidence,[],1),N,N);
G=G+G';
slots=reshape(1:n,h,w);
a=slots(1:end-1,:);b=slots(:,1:end-1);
u=[a(:);b(:)];v=[a(:)+1;b(:)+h];
d=[2*ones(numel(a),1);ones(numel(b),1)];
[y,x]=ind2sub([h w],(1:n)');
for pass=1:3
 report.passes=pass;
 e=side(L(u),d);f=side(L(v),d+2);
 mutual=mate(e)==f & mate(f)==e;
 if all(mutual),break,end
 % Split at disputed joins. Do not bind a group through tied alternatives.
 strong=mutual & (confidence(e)+confidence(f)>0);
 graph=sparse(u(strong),v(strong),1,n,n);
 [order,~,bounds]=dmperm(graph+graph'+speye(n));
 label=zeros(n,1);label(order)=repelem(1:numel(bounds)-1,diff(bounds));
 bad=find(~strong);
 if pass==1,report.conflicts=numel(bad);end
 loc=zeros(n,1);loc(ceil(L(:)/4))=1:n;
 % A neighboring candidate votes for the displacement of its component.
 edge=[e(bad);f(bad)];target=[v(bad);u(bad)];dir=[d(bad)+2;d(bad)];
 % Lower-ranked alternatives may propose moves but never validate them.
 if isempty(reserve)
  alt=idx(edge,:);valid=p(edge,:)>0;
 else
  alt=[idx(edge,:) reserve(edge,:)];
  valid=[p(edge,:)>0 repmat(confidence(edge)<.5,1,size(reserve,2))];
 end
 src=loc(ceil(alt/4));
 locked=false(numel(bounds)-1,1);
 locked(label(y==1|y==h|x==1|x==w))=true;
 keep=side(L(src),dir)==alt & src~=target & valid & ~locked(label(src));
 [r,j]=find(keep);if isempty(r),break,end
 [~,uniqueRow]=unique([r,alt(sub2ind(size(alt),r,j))],'rows');r=r(uniqueRow);j=j(uniqueRow);
 s=src(sub2ind(size(src),r,j));t=target(r);
 [votes,~,bin]=unique([label(s),y(t)-y(s),x(t)-x(s)],'rows');
 support=accumarray(bin,1);
 [~,rank]=sort(support,'descend');
 accepted=false;
 for q=reshape(rank(1:min(32,end)),1,[])
  if support(q)<2,break,end
  g=votes(q,1);from=order(bounds(g):bounds(g+1)-1)';
  yy=y(from)+votes(q,2);xx=x(from)+votes(q,3);
  if any(yy<=1|yy>=h|xx<=1|xx>=w|y(from)==1|y(from)==h|x(from)==1|x(from)==w),continue,end
  to=yy+(xx-1)*h;
  if any(label(to)==g),continue,end
  m=false(n,1);m([from;to])=true;
  cut=m(u)|m(v);
  trial=L;trial(to)=L(from);trial(from)=L(to);
  i=side(trial(u(cut)),d(cut));j=side(trial(v(cut)),d(cut)+2);
  old=e(cut);other=f(cut);
  lost=mate(old)==other & mate(other)==old;
  won=mate(i)==j & mate(j)==i;
  report.proposed=report.proposed+1;
  if nnz(won)<=nnz(lost),continue,end
  gain=sum(full(G(i+N*(j-1))))-sum(full(G(old+N*(other-1))));
  if gain<=0,continue,end
  % Veto proposals that improve graph votes at the expense of raw seams.
  if residual(i,j,A,B)>=residual(old,other,A,B),continue,end
  L=trial;report.accepted=report.accepted+1;report.gain=report.gain+gain;
  report.moved=report.moved+2*numel(from);accepted=true;break
 end
 if ~accepted,break,end
end
prior=L;D=[];timer=tic;
if nargin>=9,D=jigsaw_auto.matching.interiorEvidence(images,masks);end
[L,globalStats]=jigsaw_auto.assembly.globalReview(L,idx,c,mate,A,B,G,D);
if ~isempty(D)
 globalStats.trials=globalStats.trials+2;
 [alt,released]=jigsaw_auto.assembly.reconsiderBands(L,D,mate,A,B);
 if ~isequal(alt,L)
  globalStats.accepted=globalStats.accepted+1;
  globalStats.released=globalStats.released+released;
  L=alt;globalStats.moved=nnz(prior~=L);
 end
 globalStats.seconds=toc(timer);
end
report.globalReview=globalStats;
if globalStats.moved>0,report.beforeGlobal=prior;end
report.moved=report.moved+globalStats.moved;
report.accepted=report.accepted+globalStats.accepted;
report.proposed=report.proposed+globalStats.trials;
report.rejected=report.proposed-report.accepted;
end

function z=side(z,d)
z=z-mod(z-1,4)+mod(z-1+d,4);
end
function value=residual(i,j,A,B)
value=sum((A(i,:)-B(j,:)).^2,'all');
end
