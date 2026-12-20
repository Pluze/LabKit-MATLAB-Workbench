classdef Observations

methods (Static)
function [D,R]=distance(A,B)
n=numel(A.im);m=numel(B.im);D=10*ones(n,m);R=zeros(n,m);ai=cell(n,1);am=ai;bi=cell(m,1);bm=bi;
for i=1:n,[ai{i},am{i}]=descriptor(A.im{i},A.mask{i});end
for i=1:m,[bi{i},bm{i}]=descriptor(B.im{i},B.mask{i});end
sl=14:35;
for k=0:3
 for dx=[-2 0 2]
  for dy=[-2 0 2]
   for j=1:m
    y=circshift(rot90(bi{j},k),[dy dx 0]);ym=circshift(rot90(bm{j},k),[dy dx]);y=y(sl,sl,:);
    yl=mean(y,3);yc=y./(sum(y,3)+.10);my=ym(sl,sl)>.80;
    for i=1:n
     x=ai{i}(sl,sl,:);ok=am{i}(sl,sl)>.80&my;wn=nnz(ok);if wn<.55*22*22,continue,end
     xl=mean(x,3);lx=mean(xl(ok));ly=mean(yl(ok));gain=max(.60,min(1.65,(lx+.03)/(ly+.03)));
     dd=sqrt(sum((x-gain*y).^2,3));col=mean(min(dd(ok),.5));xc=x./(sum(x,3)+.10);dc=sqrt(sum((xc-yc).^2,3));ch=mean(dc(ok));
     zx=xl(ok)-lx;zy=yl(ok)-ly;sx=sqrt(mean(zx.^2));sy=sqrt(mean(zy.^2));texture=mean(abs(zx/max(.045,sx)-zy/max(.045,sy)));
     sh=mean(abs(am{i}(:)-ym(:)));v=.85*col+.45*ch+.055*texture+.40*sh+.045*abs(log(gain));
     if v<D(i,j),D(i,j)=v;R(i,j)=k;end
    end
   end
  end
 end
end
end
function [e,rep,kind,H]=associate(ds)
n=numel(ds);
% Orthographic sources permit much stricter full-footprint identity evidence.
% Similar artwork is NOT sufficient evidence that two physical tiles are one.
if all([ds.scan])
 [e,rep,kind,H]=associateScans(ds);return
end
if ~any([ds.scan])
 [e,rep,kind,H]=associatePhotoCohorts(ds);return
end
P=cell(n);H=cell(7,1);cuts=[.10 .14 .18 .22 .26];
for j=2:n,for i=1:j-1,[P{j,i},~]=jigsaw_auto.sourceFiles.Observations.distance(ds(j),ds(i));end,end
for h=1:5
 e=initial(ds);
 for j=2:n
  D=10*ones(numel(ds(j).im),numel(e));
  for k=1:numel(e),for r=1:size(e{k},1),a=e{k}(r,1);b=e{k}(r,2);D(:,k)=min(D(:,k),P{j,a}(:,b));end,end
  pairs=jigsaw_auto.assembly.assignRows([D repmat(cuts(h),size(D,1),size(D,1))]);pairs=sortrows(pairs,1);
  e=associateRows(e,j,pairs);
 end
 H{h}=e;
end
for mode=1:2
 e=initial(ds);
 for j=2:n
  best=[-inf -inf];winner=[];used=false(numel(ds(j).im),1);
  for i=1:j-1
   D=P{j,i};pairs=jigsaw_auto.assembly.assignRows(D);r=pairs(:,1);c=pairs(:,2);v=D(sub2ind(size(D),r,c));
   if mode==1,key=[mean(v<.16),-median(v)];
   else
    if min(size(D))<3,continue,end
    [~,a]=min(D,[],2);[~,b]=min(D,[],1);s=sort(D,2);w=sort(D,1);mutual=a(r)==c&reshape(b(c),[],1)==r;
    distinctive=mutual&(s(r,2)-s(r,1)>.035)&reshape(w(2,c)-w(1,c)>.035,[],1);key=[mean(distinctive),mean(mutual)];
   end
   if key(1)>best(1)||(key(1)==best(1)&&key(2)>best(2)),best=key;winner=[i;0];wp=pairs;end
  end
  if ~isempty(winner)
   i=winner(1);D=P{j,i};ok=(mode==1&&best(1)>=.45&&-best(2)<.21)||(mode==2&&best(1)>.55&&best(2)>.7&&numel(ds(i).im)==numel(ds(j).im));
   if ok
    for z=1:size(wp,1)
     a=wp(z,1);b=wp(z,2);if mode==1&&D(a,b)>=.36,continue,end
     for k=1:numel(e),if ismember([i b],e{k},'rows'),e{k}(end+1,:)=[j a];used(a)=true;break,end,end
    end
   end
  end
  e=appendUnmatched(e,j,find(~used));
 end
 H{5+mode}=e;
end
if n==1,e=H{1};kind='single image';
else
 cohort=H{7};total=sum(arrayfun(@(d)numel(d.im),ds));
 if sharedCount(cohort)>=.35*total,e=cohort;kind='cohort';
 else
  cut=nan(n,n);
  for j=2:n
   for i=1:j-1
   D=P{j,i};p=jigsaw_auto.assembly.assignRows(D);v=sort(D(sub2ind(size(D),p(:,1),p(:,2))));if numel(v)<4,continue,end
   gap=diff(v);valid=v(1:end-1)<.24&v(2:end)>.14&gap>.045&(1:numel(gap))'>=3;gap(~valid)=-inf;[a,k]=max(gap);if isfinite(a),cut(i,j)=(v(k)+v(k+1))/2;end
   end
  end
  cut=cut(isfinite(cut));threshold=.14;if ~isempty(cut),threshold=max(.12,min(.26,median(cut)));end
  [~,k]=min(abs(cuts-threshold));e=H{k};kind=sprintf('gap %.3f',threshold);
 end
 if sharedCount(cohort)>sharedCount(e)&&sharedCount(cohort)>=.50*min(arrayfun(@(d)numel(d.im),ds)),e=cohort;kind='source cohort hypothesis';end
end
rep=zeros(numel(e),2);q=[40 40;140 40;140 140;40 140];
for k=1:numel(e)
 v=e{k};scan=arrayfun(@(i)ds(i).scan,v(:,1));if any(scan),v=v(scan,:);end
 s=inf(size(v,1),1);for j=1:size(v,1),i=v(j,1);b=v(j,2);a=ds(i).im{b};m=ds(i).mask{b};g=mean(a,3);g=g(m);s(j)=jigsaw_auto.geometry.PieceGeometry.fit(m,q)+.04*mean(g>.98)+.02*mean(g<.035);end
 [~,j]=min(s);rep(k,:)=v(j,:);
end
end
function p=calibrate(A,B)
[D,R]=jigsaw_auto.sourceFiles.Observations.distance(A,B);p=[];if min(size(D))<2,return,end
pairs=jigsaw_auto.assembly.assignRows(D);s=sort(D,2);[~,a]=min(D,[],2);[~,b]=min(D,[],1);X=cell(size(pairs,1),1);Y=X;cnt=0;
for k=1:size(pairs,1)
 i=pairs(k,1);j=pairs(k,2);if s(i,2)-s(i,1)<.025||a(i)~=j||b(j)~=i,continue,end
 x=A.im{i};m=A.mask{i};y=rot90(B.im{j},R(i,j));n=rot90(B.mask{j},R(i,j));v=m&n;v(1:45,:)=false;v(137:end,:)=false;v(:,1:45)=false;v(:,137:end)=false;
 ix=find(v');ix=ix(1:20:end);[xx,yy]=ind2sub([181 181],ix);ix=sub2ind([181 181],yy,xx);
 x=reshape(x,[],3);y=reshape(y,[],3);cnt=cnt+1;X{cnt}=x(ix,:);Y{cnt}=y(ix,:);
end
if cnt<3,return,end
X=vertcat(X{:});Y=vertcat(Y{:});
lo=[-.35*ones(1,3) .5*ones(1,6)];hi=[.35*ones(1,3) 3*ones(1,3) 2*ones(1,3)];z=[zeros(1,3) ones(1,6)];z=log((z-lo)./(hi-z));decode=@(z)lo+(hi-lo)./(1+exp(-z));fun=@(z)sum(sum(sqrt(1+((jigsaw_auto.sourceFiles.Observations.apply(X,decode(z))-Y)/.025).^2)-1));
z=fminsearch(fun,z,optimset('MaxIter',1500,'MaxFunEvals',3000,'Display','off'));p=decode(z);
end
function a=apply(a,p)
if ndims(a)==3,p1=reshape(p(1:3),1,1,3);p2=reshape(p(4:6),1,1,3);p3=reshape(p(7:9),1,1,3);else,p1=p(1:3);p2=p(4:6);p3=p(7:9);end
a=max(0,min(1,(a+p1).*p2)).^p3;
end
end
end
function [a,m]=descriptor(a,m)
% scipy zoom grid_mode=false aligns endpoints.
[x,y]=meshgrid(linspace(1,181,48));b=zeros(48,48,3);for ch=1:3,b(:,:,ch)=interp2(a(:,:,ch),x,y);end;a=b;m=interp2(double(m),x,y);
end
function [e,rep,kind,H]=associatePhotoCohorts(ds)
e=initial(ds);kind='distinctive cross-source cohort';
for i=2:numel(ds)
 N=numel(ds(i).im);D=10*ones(N,numel(e));
 for j=1:i-1
  d=jigsaw_auto.sourceFiles.Observations.distance(ds(i),ds(j));if min(size(d))<2,continue,end
  pairs=jigsaw_auto.assembly.assignRows(d);r=pairs(:,1);c=pairs(:,2);
  s=sort(d,2);t=sort(d,1);[~,a]=min(d,[],2);[~,b]=min(d,[],1);
  v=d(sub2ind(size(d),r,c));
  mutual=a(r)==c&reshape(b(c),[],1)==r;
  dg=s(r,2)-s(r,1);cg=reshape(t(2,c)-t(1,c),[],1);
  distinctive=mutual&dg>.10&cg>.10&v<.28;
  cohort=nnz(distinctive)>=max(3,.30*min(size(d)));
  vv=sort(v);z=diff(vv);ok=vv(1:end-1)<.26&vv(2:end)>.16&z>.045&(1:numel(z))'>=3;
  threshold=.20;if any(ok),z(~ok)=-inf;[~,k]=max(z);threshold=(vv(k)+vv(k+1))/2;end
  for k=1:size(pairs,1)
   rr=r(k);cc=c(k);
   accept=(cohort&&v(k)<min(.28,threshold))||(v(k)<.13&&mutual(k)&&dg(k)>.10&&cg(k)>.10);
   if ~accept,continue,end
   for h=1:numel(e)
    if ismember([j cc],e{h},'rows'),D(rr,h)=min(D(rr,h),v(k));break,end
   end
  end
 end
 p=jigsaw_auto.assembly.assignRows([D .29*ones(N,N)]);
 e=associateRows(e,i,p);
end
rep=zeros(numel(e),2);q=[40 40;140 40;140 140;40 140];
for k=1:numel(e)
 v=e{k};s=zeros(size(v,1),1);
 for j=1:size(v,1)
  i=v(j,1);b=v(j,2);a=ds(i).im{b};m=ds(i).mask{b};g=mean(a,3);g=g(m);
  s(j)=jigsaw_auto.geometry.PieceGeometry.fit(m,q)+.04*mean(g>.98)+.02*mean(g<.035);
 end
 [~,j]=min(s);rep(k,:)=v(j,:);
end
H={e};
end
function [e,rep,kind,H]=associateScans(ds)
e=initial(ds);kind='strict full-footprint scan identity';
for j=2:numel(ds)
 N=numel(ds(j).im);D=10*ones(N,numel(e));
 for a=1:N
  for k=1:numel(e)
   v=e{k};cost=zeros(size(v,1),1);
   for b=1:size(v,1)
    cost(b)=scanScore(ds(j).im{a},ds(j).mask{a},ds(v(b,1)).im{v(b,2)},ds(v(b,1)).mask{v(b,2)});
   end
   D(a,k)=max(cost); % require consistency with every prior observation
  end
 end
 % Absolute evidence plus a distinct mutual match; ambiguous pieces stay separate.
 [~,rr]=min(D,[],2);[~,cc]=min(D,[],1);
 Q=10*ones(size(D));
 for a=1:N
  k=rr(a);row=sort(D(a,:));col=sort(D(:,k));
  runnerR=10;runnerC=10;
  if numel(row)>1,runnerR=row(2);end
  if numel(col)>1,runnerC=col(2);end
  if cc(k)==a && D(a,k)<.09 && runnerR-D(a,k)>.04 && runnerC-D(a,k)>.04,Q(a,k)=D(a,k);end
 end
 pairs=jigsaw_auto.assembly.assignRows([Q .09*ones(N,N)]);
 e=associateRows(e,j,pairs);
end
rep=zeros(numel(e),2);
for k=1:numel(e),rep(k,:)=e{k}(1,:);end
H={e};
end
function best=scanScore(a,m,b,n)
best=10;
for k=0:3
 B=rot90(b,k);M=rot90(n,k);
 for dy=-2:2:2
  for dx=-2:2:2
   V=circshift(B,[dy dx 0]);S=circshift(M,[dy dx]);
   sh=nnz(xor(m,S))/max(1,nnz(m|S));if sh>.045,continue,end
   ok=jigsaw_auto.pixels.shrink(m&S,jigsaw_auto.pixels.footprint('diamond',4));if nnz(ok)<100,continue,end
   X=reshape(a,[],3);Y=reshape(V,[],3);X=X(ok(:),:);Y=Y(ok(:),:);
   raw=mean(vecnorm(X-Y,2,2));if raw>.055,continue,end
   X=X-mean(X,1);Y=Y-mean(Y,1);if min(sqrt(mean(X(:).^2)),sqrt(mean(Y(:).^2)))<.025,continue,end
   ncc=sum(X(:).*Y(:))/max(eps,norm(X(:))*norm(Y(:)));if ncc<.93,continue,end
   best=min(best,raw+.5*sh+.15*(1-ncc));
  end
 end
end
end
function e=initial(ds),e=arrayfun(@(i)[1 i],1:numel(ds(1).im),'UniformOutput',false);end

function groups=associateRows(groups,source,pairs)
matched=pairs(:,2)<=numel(groups);
for k=find(matched)'
    col=pairs(k,2);
    groups{col}(end+1,:)=[source pairs(k,1)];
end
groups=appendUnmatched(groups,source,pairs(~matched,1));
end

function groups=appendUnmatched(groups,source,rows)
extra=arrayfun(@(row)[source row],rows(:)','UniformOutput',false);
groups=[groups extra];
end

function count=sharedCount(entities)
count=sum(cellfun(@(x)size(x,1)>1,entities));
end
