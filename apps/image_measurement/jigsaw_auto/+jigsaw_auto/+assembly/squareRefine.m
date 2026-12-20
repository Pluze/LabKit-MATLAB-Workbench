function [L,primary]=squareRefine(seeds,A,B,partner,idx,cost,border)
% Optimize every proposal under the same symmetric physical seam score.
n=numel(seeds{1});N=4*n;
raw=max(0,sum(A.^2,2)+sum(B.^2,2)'-2*A*B')/(size(A,2)*(2/255)^2);
raw(ceil((1:N)'/4)==ceil((1:N)/4))=inf;
plain=center(log1p(raw));D=plain;
gain=min(4,log((cost(:,end)+1e-6)./(cost+1e-6)));
ix=(1:N)'+N*(idx-1);D(ix)=D(ix)-gain;D=(D+D')/2;
if nargin>=7 && ~isempty(border)
 D=D+4*(double(border)+double(border'));
end
L=polish(grow(seeds,D,partner),D,partner,nargin<7);
if nargout>1,primary=L;end
% A different search metric can escape the ranked objective's local minimum.
% A complete reciprocal assembly has no disputed interior seams to revisit.
if nargin>=7 || isscalar(seeds) || jigsaw_auto.assembly.layoutSupport(L,partner)==2*n-sum(size(L)),return,end
best=energy(L,D);
for metric=1:2
 if metric==1,E=plain;else,E=center(sqrt(raw));end
 alt=grow(seeds(1),E,partner);
 if isequal(alt,L),continue,end
 trial=polish(improve(alt,D),D,partner,true);
 value=energy(trial,D);
 if value<best,best=value;L=trial;end
end
end
function D=center(D)
D=(D+D')/2;base=min(D,[],2);D=D-.5*(base+base');
end
function best=grow(seeds,D,partner)
score=inf;opened=[];seen=cell(numel(seeds),3);
for j=1:numel(seeds)
 L=seeds{j};
 for phase=1:3
  if phase==1
   proposal=L;
  elseif phase==2
   proposal=jigsaw_auto.assembly.growSquare(L,D,partner,true);
  else
   if isequal(opened,best),continue,end
   opened=best;proposal=jigsaw_auto.assembly.growSquare(best,D,partner,false);
   if isequal(proposal,best),continue,end
  end
  if any(cellfun(@(s)isequal(s,proposal),seen(:))),continue,end
  seen{j,phase}=proposal;
  [trial,value]=improve(proposal,D);
  if value<score,best=trial;score=value;end
 end
end
end
function L=polish(best,D,partner,blocks)
n=numel(best);
L=swapWeak(best,D);
if blocks && jigsaw_auto.assembly.layoutSupport(L,partner)<1.75*n && min(size(L))>=4
 for pass=1:2
  old=L;
  for d=0:1
   for offset=0:1
    for parity=0:1
     L=domino(L,d,offset,parity,D);
    end
   end
   L=rot90(L);
  end
  L=rot90(L,2);
  L=reverseStrip(L,D);
  if isequal(old,L),break,end
  [L,~]=improve(L,D);L=swapWeak(L,D);
 end
end
end
function [L,score]=improve(L,D)
n=numel(L);
[y,x]=ndgrid(1:size(L,1),1:size(L,2));
delta=[-1 0;0 1;1 0;0 -1];
for pass=1:14
 before=L;
 for d=0:1
  u=side(L,d+2);v=side(circshift(L,-1,1),d);
  loss=sum(D(u+(v-1)*4*n),2);
  [best,k]=max(loss);
  if best>loss(end)+1e-7,L=circshift(L,-k,1);end
  L=alignRows(L,D,d);
  L=rot90(L);
 end
 L=rot90(L,2);
 for parity=0:1
  cells=find(mod(y+x,2)==parity);h=numel(cells);
  base=4*floor((L(cells)-1)/4);states=base+(1:4);
  C=zeros(h,h*4);
  for d=0:3
   r=y(cells)+delta(d+1,1);c=x(cells)+delta(d+1,2);
   ok=r>=1 & r<=size(L,1) & c>=1 & c<=size(L,2);
   b=side(L(r(ok)+(c(ok)-1)*size(L,1)),d+2);
   a=side(states(:),d);
   C(ok,:)=C(ok,:)+D(b,a);
  end
  [cost,rot]=min(reshape(C,h,h,4),[],3);
  pairs=jigsaw_auto.assembly.assignRows(cost);ix=pairs(:,1)+(pairs(:,2)-1)*h;
  if sum(cost(ix))<trace(cost)-1e-8
   L(cells(pairs(:,1)))=base(pairs(:,2))+rot(ix);
  else
   idx=(1:h+1:h*h)';L(cells)=base+rot(idx);
  end
 end
 if isequal(before,L),break,end
end
if nargout>1,score=energy(L,D);end
end
function score=energy(L,D)
n=numel(L);
score=0;
for d=0:1
 u=side(L(2:end,:),d);v=side(L(1:end-1,:),d+2);
 score=score+sum(D(u+(v-1)*4*n),'all');
 L=rot90(L);
end
end
function L=alignRows(L,D,d)
% Dynamic programming over cyclic shifts of entire rows. A transition
% depends only on the relative shift, including for rectangular boards.
[h,w]=size(L);N=size(D,1);
if w>64 || w<2,return,end
a=side(L,d+1);b=side(circshift(L,-1,2),d+3);
cut=D(a+(b-1)*N);cut=circshift(cut,1,2);
u=side(L(2:end,:),d);v=side(L(1:end-1,:),d+2);
bridge=zeros(h-1,w);
for j=1:w
 bridge(:,j)=sum(D(circshift(u,1-j,2)+(v-1)*N),2);
end
relative=1+mod((1:w)-(1:w)',w);
prev=zeros(h,w);cost=-cut(1,:);
for i=2:h
 row=bridge(i-1,:);
 [cost,prev(i,:)]=min(cost'+row(relative),[],1);
 cost=cost-cut(i,:);
end
[~,k]=min(cost);
for i=h:-1:1
 L(i,:)=circshift(L(i,:),1-k,2);k=prev(i,k);
end
end
function a=side(v,d)
a=v-mod(v-1,4)+mod(v-1+d,4);
end
function L=swapWeak(L,D)
% Swap a pair across checkerboard colors and optimize both rotations.
% Recompute only the affected physical seams, counting their shared side once.
[h,w]=size(L);n=numel(L);N=4*n;
grid=reshape(1:n,h,w);slots=zeros(n,4);
slots(grid(2:end,:),1)=reshape(grid(1:end-1,:),[],1);
slots(grid(:,1:end-1),2)=reshape(grid(:,2:end),[],1);
slots(grid(1:end-1,:),3)=reshape(grid(2:end,:),[],1);
slots(grid(:,2:end),4)=reshape(grid(:,1:end-1),[],1);
for pass=1:16
 loss=zeros(n,1);
 for d=1:4
  i=find(slots(:,d));j=slots(i,d);
  loss(i)=loss(i)+D(side(L(i),d-1)+(side(L(j),d+1)-1)*N);
 end
 [~,weak]=maxk(loss./sum(slots>0,2),min(32,n));
 [a,b]=find(triu(true(numel(weak),numel(weak)),1));a=weak(a);b=weak(b);
 [u,v]=ndgrid(1:4);x=4*floor((L(b)-1)/4)+u(:)';y=4*floor((L(a)-1)/4)+v(:)';
 value=-loss(a)-loss(b)+zeros(1,16);
 for d=1:4
  for k=1:2
   if k==1,i=a;j=b;candidate=x;else,i=b;j=a;candidate=y;end
   dest=slots(i,d);q=find(dest>0 & dest~=j);
   value(q,:)=value(q,:)+D(side(candidate(q,:),d-1)+(side(L(dest(q)),d+1)-1)*N);
  end
  q=find(slots(a,d)==b);
  value(q,:)=value(q,:)+D(side(x(q,:),d-1)+(side(y(q,:),d+1)-1)*N) ...
      +D(side(L(a(q)),d-1)+(side(L(b(q)),d+1)-1)*N);
 end
 [gain,k]=min(value(:));if gain>=-1e-8,break,end
 i=mod(k-1,numel(a))+1;L(a(i))=x(k);L(b(i))=y(k);
end
end
function L=domino(L,d,offset,parity,D)
% Reassign disjoint pairs with no shared external edge.
[h,w]=size(L);
[y,x]=ndgrid(1:h,1+offset:2:w-1);
q=find(mod(y+floor((x-offset)/2),2)==parity);
a=y(q)+(x(q)-1)*h;m=numel(a);
if m<2,return,end
C=zeros(m,2*m);
for k=0:1
 t=a+k*h;u=[L(t);side(L(a+(1-k)*h),2)];
 for z=[0 2 3-2*k]
  if z==0,i=find(y(q)>1);j=t(i)-1;
  elseif z==2,i=find(y(q)<h);j=t(i)+1;
  elseif z==3,i=find(x(q)>1);j=t(i)-h;
  else,i=find(x(q)+1<w);j=t(i)+h;
  end
  C(i,:)=C(i,:)+D(side(L(j),z+d+2),side(u,z+d));
 end
end
[V,r]=min(reshape(C,m,m,2),[],3);
P=jigsaw_auto.assembly.assignRows(V);ix=P(:,1)+(P(:,2)-1)*m;
if sum(V(ix))<trace(C(:,1:m))-1e-8
 rev=r(ix)-1;b=a(P(:,2));t=a(P(:,1));
 left=side(L(b+rev*h),2*rev);right=side(L(b+(1-rev)*h),2*rev);
 L(t)=left;L(t+h)=right;
end
end
function L=reverseStrip(L,D)
% Reverse an interval while preserving all its internal contacts.
N=size(D,1);
for d=0:1
 [h,w]=size(L);
 [i,j]=find(triu(true(w),1));
 for row=1:h
  u=L(row,:);v=side(u,2);C=zeros(w);
  for z=[0 2]
   y=row+z-1;if y<1 || y>h,continue,end
   a=side(L(y,:),d+z+2);
   C=C+D(a,side(v,d+z))-D(a'+N*(side(u',d+z)-1));
  end
  % Prefix sums along anti-diagonals.
  for r=2:w,C(r,1:end-1)=C(r,1:end-1)+C(r-1,2:end);end
  cost=C(j+w*(i-1));q=find(i>1 & j<w);
  cost(q)=cost(q)-C(i(q)-1+w*j(q));
  for z=0:1
   if z==0,t=i-1;b=i;c=j;else,t=j+1;b=j;c=i;end
   q=find(t>=1 & t<=w);
   a=side(u(t(q)),d+1+2*z);
   cost(q)=cost(q)+(D(a+N*(side(v(c(q)),d+3+2*z)-1))-D(a+N*(side(u(b(q)),d+3+2*z)-1)))';
  end
  [gain,t]=min(cost);if gain<-1e-8,L(row,i(t):j(t))=v(j(t):-1:i(t));end
 end
 L=rot90(L);
end
L=rot90(L,2);
end
