classdef LayoutSearch

methods (Static)
function g=grids(n,f,missing)
if nargin<3,missing=false;end
limit=floor(sqrt(2.7*n))+1;
g=zeros(sum(max(0,floor(2.7*n./(2:limit))-(2:limit)+1)),3);
count=0;
for r=2:limit
 for c=r:floor(2.7*n/r)
 if r*c<n||(~missing&&r*c~=n),continue,end
 count=count+1;g(count,:)=[.12*abs(nnz(f<4.5)-2*(r+c))+.20*log(c/r)^2+.1*(r*c-n),r,c];
 end
end
g=sortrows(g(1:count,:),[1 2 3]);
end
function [S,b,in]=states(C,f,rel)
N=numel(f);i=floor((0:N-1)'/4);r=mod((0:N-1)',4);base=min(C,[],2);D=C+rel*(C-base)+rel*(C-base');S=cell(1,4);
for g=0:3,a=4*i+mod(r+g,4)+1;z=4*i+mod(r+g+2,4)+1;S{g+1}=D(a,z);end
ff=f(4*i+mod(r+(0:3),4)+1);b=min(2.5,(ff/4.5).^1.25*.65);in=max(0,1-ff/4.5)*1.5;
end
function [L,value]=full(C,f,rel,width,orders,limit,prior)
if nargin<7,prior=f;end
if nargin<6,limit=4;end
if nargin<5,orders=3;end
N=numel(f);n=N/4;[S,b,in]=jigsaw_auto.assembly.LayoutSearch.states(C,f,rel);g=jigsaw_auto.assembly.LayoutSearch.grids(n,prior);L=[];value=inf;
% For photo proposals the perimeter has already selected candidate grids.
% Avoid charging a second per-edge penalty on top of boundary costs.
if ~isscalar(limit)
 g=limit;limit=size(g,1);borderWeight=0;
else
 borderWeight=.15;
end
for k=1:min(limit,size(g,1))
 R=g(k,2);K=g(k,3);[B,neigh,y,x]=grid(R,K);bc=double(B)*b'+double(~B)*in';
 seq={1:n,reshape(reshape(1:n,K,R)',1,[])};[~,ix]=sort(abs(y-(R-1)/2)+abs(x-(K-1)/2),'ascend');seq{3}=ix';
 for j=1:orders
  [hist,cost]=beam(seq{j},S,bc,neigh,n,width,18,0);
  if isempty(hist),continue,end
  val=cost(1)/max(1,2*n-R-K)+borderWeight*abs(nnz(prior<4.5)-2*(R+K))+.09*log(K/R)^2;
  if val<value,value=val;L=reshape(hist(1,:),K,R)';end
 end
end
end
function [L,value,trials]=sparse(C,f,t,width,advance,live,im)
if nargin<6,live=[];end
if nargin<5,advance=@(~)[];end
N=numel(f);n=N/4;[S,b,in]=jigsaw_auto.assembly.LayoutSearch.states(C,f,.55);good=double(t)*double(t)'<0&isfinite(C);v=C;v(~good)=inf;v=sort(v,2);mn=v(:,1);sec=v(:,2);mn(~isfinite(mn))=3;sec(~isfinite(sec))=mn(~isfinite(sec))+1;th=max(.7,min(3.5,mn+max(.15,min(.9,.6*(sec-mn)))));
id=floor((0:N-1)'/4);r=mod((0:N-1)',4);
for g=0:3,a=4*id+mod(r+g,4)+1;z=4*id+mod(r+g+2,4)+1;S{g+1}=[S{g+1}-.5*(th(a)+th(z)')-1.25 zeros(N,1);zeros(1,N+1)];end
g=jigsaw_auto.assembly.LayoutSearch.grids(n,f,true);value=inf;L=[];trials=repmat(struct('cost',0,'layout',[]),1,2*(14+3));trialCount=0;
% Screen every grid with a narrow beam, then refine the best dimensions.
count=min(14,size(g,1));ranks=inf(1,count);todo=1:count;
for pass=1:2
 if pass==1,beamWidth=min(width,480);else
  [~,todo]=mink(ranks,min(3,count));beamWidth=width;
 end
 for index=1:numel(todo)
 k=todo(index);
 R=g(k,2);K=g(k,3);M=R*K;holes=M-n;[B,neigh]=grid(R,K);bc=[1.25*(double(B)*b'+double(~B)*in') zeros(M,1)];
 seq={1:M,reshape(reshape(1:M,K,R)',1,[])};
 for j=1:2
  fraction=(2*index+j-3)/(2*numel(todo));
  if pass==1,advance(.3*fraction);else,advance(.3+.7*fraction);end
  [hist,cost]=beam(seq{j},S,bc,neigh,n,beamWidth,22,holes);
  if isempty(hist),continue,end
  val=cost(1)+holes+.3*log(K/R)^2;lay=reshape(hist(1,:),K,R)';lay(lay==N+1)=0;ranks(k)=min(ranks(k),val);trialCount=trialCount+1;trials(trialCount)=struct('cost',val,'layout',lay);
  if ~isempty(live),live('Testing sparse layout',im,lay);end
  if val<value,value=val;L=lay;end
 end
end
end
trials=trials(1:trialCount);
end
function [L,bestE]=lns(L,C,f,rel,iterations)
if isempty(L),bestE=inf;return,end
[R,K]=size(L);n=R*K;[S,b,in]=jigsaw_auto.assembly.LayoutSearch.states(C,f,rel);[B,neigh,y,x]=grid(R,K);bc=double(B)*b'+double(~B)*in';
current=reshape(L',1,[]);best=current;bestE=energy(current,bc,neigh,S);rngs=RandStream('mt19937ar','Seed',725);
for it=0:iterations-1
 e=bc(sub2ind(size(bc),(1:n)',current'));for g=1:4,ok=find(neigh(:,g)>0);e(ok)=e(ok)+S{g}(sub2ind(size(S{g}),current(ok)',current(neigh(ok,g))'));end
 if mod(it,3)==0
  w=exp(max(-7,min(0,e-max(e))));j=weighted(rngs,w,1);[~,ord]=sort(abs(y-y(j))+abs(x-x(j))+.7*rand(rngs,n,1));pos=ord(1:randi(rngs,[4 min(n,11)]))';
 elseif mod(it,3)==1,pos=weighted(rngs,e+1,min(n,randi(rngs,[4 8])));
 else,pos=randperm(rngs,n,min(n,randi(rngs,[4 10])));
 end
 fixed=true(1,n);fixed(pos)=false;pieces=ceil(current(pos)/4);st=reshape((4*(pieces(:)-1)+(1:4))',1,[]);pcount=numel(pos);order=zeros(1,pcount);avail=pos;done=fixed;
 while ~isempty(avail)
  score=zeros(size(avail));for k=1:numel(avail),j=avail(k);v=neigh(j,:);score(k)=nnz(done(v(v>0)))+.7*nnz(B(j,:));end
  [~,k]=max(score);j=avail(k);order(pcount-numel(avail)+1)=j;done(j)=true;avail(k)=[];
 end
 hist=current;cost=0;used=false(1,pcount);done=fixed;
 for j=order
  v=cost+bc(j,st);v(used(:,ceil((1:numel(st))/4)))=inf;
  for g=1:4,k=neigh(j,g);if k>0&&done(k),v=v+S{g}(st,hist(:,k))';end,end
  [val,ix]=mink(v,min(12,numel(st)),2);[vv,take]=mink(val(:),min(250,numel(val)));ok=isfinite(vv);take=take(ok);vv=vv(ok);if isempty(take),break,end
  [old,~]=ind2sub(size(val),take);
  old=old(:);a=reshape(ix(take),[],1);hist=hist(old,:);used=used(old,:);
  hist(:,j)=reshape(st(a),[],1);used(sub2ind(size(used),(1:numel(a))',ceil(a/4)))=true;cost=vv;done(j)=true;
 end
 if ~all(done),continue,end
 cand=hist(1,:);E=energy(cand,bc,neigh,S);
 if E<bestE-1e-8,best=cand;bestE=E;current=cand;elseif mod(it,7)==0&&E<bestE+.25,current=cand;else,current=best;end
end
L=reshape(best,K,R)';
end
function r=residual(L,S)
[R,K]=size(L);a=zeros(R,K);n=a;
for y=1:R
 for x=1:K
 if L(y,x)==0,continue,end
 for g=[2 3]
  yy=y+(g==3);xx=x+(g==2);if yy>R||xx>K||L(yy,xx)==0,continue,end
  v=S{g}(L(y,x),L(yy,xx));a(y,x)=a(y,x)+v;a(yy,xx)=a(yy,xx)+v;n(y,x)=n(y,x)+1;n(yy,xx)=n(yy,xx)+1;
 end
 end
end
r=a./n;
end
end
end
function [B,neigh,y,x]=grid(R,K)
M=R*K;z=(1:M)';y=floor((z-1)/K);x=mod(z-1,K);B=[y==0 x==K-1 y==R-1 x==0];neigh=[z-K z+1 z+K z-1];neigh(B)=0;
end
function [hist,cost]=beam(seq,S,bc,neigh,n,width,k,holes)
N=n*4;M=numel(seq);ids=ceil((1:N)/4);hist=zeros(1,M);cost=0;used=false(1,n);placed=false(1,M);nh=0;
for step=1:M
 p=seq(step);v=cost+bc(p,:);part=v(:,1:N);part(used(:,ids))=inf;v(:,1:N)=part;
 if size(v,2)>N,v(nh>=holes,N+1)=inf;v(holes-nh>=M-step+1,1:N)=inf;end
 for g=1:4,j=neigh(p,g);if j>0&&placed(j),v=v+S{g}(:,hist(:,j))';end,end
 [val,ix]=mink(v,min(k,size(v,2)),2);[vv,take]=mink(val(:),min(width,numel(val)));keep=isfinite(vv);take=take(keep);vv=vv(keep);if isempty(take),hist=[];cost=[];return,end
 [old,~]=ind2sub(size(val),take);
 old=old(:);st=reshape(ix(take),[],1);
 hist=hist(old,:);used=used(old,:);nh=reshape(nh(old),[],1)+double(st==N+1);
 hist(:,p)=st;ok=find(st<=N);
 used(sub2ind(size(used),ok,ceil(st(ok)/4)))=true;cost=vv;placed(p)=true;
end
end
function v=energy(x,bc,neigh,S)
n=numel(x);v=sum(bc(sub2ind(size(bc),(1:n)',x')));for g=[2 3],ok=find(neigh(:,g)>0);v=v+sum(S{g}(sub2ind(size(S{g}),x(ok)',x(neigh(ok,g))')));end
end
function ix=weighted(s,w,k)
w=w(:);ix=zeros(1,k);for j=1:k,c=cumsum(w);u=rand(s)*c(end);i=find(c>u,1);if isempty(i),i=find(w>0,1);end;ix(j)=i;w(i)=0;end
end
