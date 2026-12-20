classdef PieceGeometry
% All internal point coordinates are zero-based [x y].
methods (Static)
function [a,m]=rectify(a,m,q)
H=homog([40 40;140 40;140 140;40 140],q);
if isempty(H),error('Degenerate quadrilateral');end
[x,y]=meshgrid(0:180);[u,v]=map(H,[x(:),y(:)]);u=reshape(u,181,181)+1;v=reshape(v,181,181)+1;
m=interp2(double(m),u,v,'nearest',0)>.5;
b=zeros(181,181,3);for k=1:3,b(:,:,k)=interp2(a(:,:,k),u,v,'linear',1);end
a=b;for k=1:3,b=a(:,:,k);b(~m)=1;a(:,:,k)=b;end
end
function v=fit(m,q)
H=homog([0 0;1 0;1 1;0 1],q);if isempty(H),v=10;return,end
[p,l]=stencil();[x,y]=map(H,p);a=interp2(double(m),x+1,y+1,'linear',0);v=mean(1-a(l))+mean(a(~l));
end
function p=contour(m)
C=contourc(double(m),[.5 .5]);i=1;p=[];
while i<size(C,2)
 n=C(2,i);if n>size(p,1),p=C(:,i+(1:n))'-1;end;i=i+n+1;
end
if size(p,1)>1&&norm(p(1,:)-p(end,:))<1e-8,p(end,:)=[];end
end
function [q,best]=core(m)
p=jigsaw_auto.geometry.PieceGeometry.contour(m);q=[];best=-inf;if size(p,1)<8,return,end
if sum(cross2(p,circshift(p,-1,1)))<0,p=flipud(p);end
p=[p;p(1,:)];L=[0;cumsum(vecnorm(diff(p),2,2))];n=floor(L(end));if n<12,return,end
p=interp1(L,p,(0:n-1)'*L(end)/n);pitch=sqrt(nnz(m));s=max(3,floor(.045*pitch));
ps=smoothwrap(p,1.1);sc=.7*turn(ps,s)+.3*turn(ps,2*s);[~,ix]=sort(sc,'descend');sel=zeros(1,14);selected=0;
for j=ix'
 if sc(j)<.42,break,end
 if any(min(mod(j-sel(1:selected),n),mod(sel(1:selected)-j,n))<.11*pitch),continue,end
 selected=selected+1;sel(selected)=j;if selected>=14,break,end
end
cc=zeros(selected,2);valid=zeros(1,selected);err=valid;accepted=0;
for i=sel(1:selected)
 a=max(2,floor(.025*pitch)):max(5,floor(.11*pitch))-1;
 [n1,r1,e1]=linefit(ps(mod(i-a-1,n)+1,:));[n2,r2,e2]=linefit(ps(mod(i+a-1,n)+1,:));
 A=[n1;n2];if abs(det(A))<.45,continue,end
 x=(A\[r1;r2])';if norm(x-ps(i,:))>.08*pitch,continue,end
 accepted=accepted+1;valid(accepted)=i;cc(accepted,:)=x;err(accepted)=(e1+e2)/pitch;
end
valid=valid(1:accepted);
if numel(valid)<4,return,end
[valid,k]=sort(valid);cc=cc(k,:);err=err(k);com=nchoosek(1:numel(valid),4);dist=jigsaw_auto.pixels.distance(m&~jigsaw_auto.pixels.shrink(m,jigsaw_auto.pixels.footprint('diamond',1)));
t=[.02 .06 .10 .14 .18 .82 .86 .90 .94 .98];
for k=1:size(com,1)
 j=com(k,:);a=cc(j,:);v=circshift(a,-1,1)-a;le=vecnorm(v,2,2);
 if any(cross2(v,circshift(v,-1,1))<=0)||min(le)<.35*pitch||max(le)>1.9*pitch,continue,end
 ar=abs(sum(cross2(a,circshift(a,-1,1))))/2;
 if ar<=.62*nnz(m)||ar>=1.55*nnz(m),continue,end
 ix=valid(j);ratio=diff([ix ix(1)+n])'./le;if any(ratio>2.1|ratio<.85),continue,end
 d=shoulder(a,t,dist,pitch);
 val=sum(sc(ix))-10*sum(err(j))-25*mean(d(:))/pitch-10*max(mean(d,2))/pitch-.8*abs(log(ar/nnz(m)))-.7*mean(abs(log(le./circshift(le,2))))-18*jigsaw_auto.geometry.PieceGeometry.fit(m,a);
 if val>best,best=val;q=a;end
end
q=canonical(q);
end
function [q,best]=houghquad(m)
e=m&~jigsaw_auto.pixels.shrink(m,jigsaw_auto.pixels.footprint('diamond',1));[y,x]=find(e);p=[x-1,y-1];center=mean(p,1);p=p-center;pitch=sqrt(nnz(m));dist=jigsaw_auto.pixels.distance(e);
ang=deg2rad(0:2:178);nn=[cos(ang);sin(ang)]';rho=p*nn';lim=ceil(max(abs(rho(:))))+2;h=zeros(2*lim+1,numel(ang));
for i=1:numel(ang),h(:,i)=accumarray(round(rho(:,i))+lim+1,1,[2*lim+1,1]);end
h=jigsaw_auto.pixels.gaussian(h,[1 .65],'Padding','symmetric','FilterSize',[9 7]);[~,ord]=sort(h(:),'descend');peaks=zeros(36,4);peakCount=0;q=[];best=-inf;
for j=ord'
 [r,a]=ind2sub(size(h),j);r=r-lim-1;n=nn(a,:);
 if abs(r)<.12*pitch||abs(r)>pitch,continue,end
 dotp=peaks(:,1:2)*n';if any(abs(dotp)>.97&abs(r-dotp.*peaks(:,3))<.09*pitch),continue,end
 peakCount=peakCount+1;peaks(peakCount,:)=[n r h(j)];if peakCount==36,break,end
end
peaks=peaks(1:peakCount,:);
if size(peaks,1)<4,return,end
com=nchoosek(1:size(peaks,1),2);pairs=zeros(size(com,1),7);used=0;
for k=1:size(com,1)
 a=peaks(com(k,1),:);b=peaks(com(k,2),:);
 if a(3)<0,a(1:3)=-a(1:3);end
 if b(3)<0,b(1:3)=-b(1:3);end
 if dot(a(1:2),b(1:2))>-.85||a(3)+b(3)<=.45*pitch||a(3)+b(3)>=1.8*pitch,continue,end
 used=used+1;pairs(used,:)=[a(1:3) b(1:3) a(4)+b(4)];
end
pairs=sortrows(pairs(1:used,:),-7);pairs=pairs(1:min(45,end),:);if size(pairs,1)<2,return,end
com=nchoosek(1:size(pairs,1),2);
for k=1:size(com,1)
 a=pairs(com(k,1),:);b=pairs(com(k,2),:);if abs(dot(a(1:2),b(1:2)))>.65,continue,end
 ls=[a(1:3);b(1:3);a(4:6);b(4:6)];pts=zeros(4,2);ok=true;
 for i=1:4,j=mod(i,4)+1;A=ls([i j],1:2);if abs(det(A))<1e-6,ok=false;break,end;pts(i,:)=(A\ls([i j],3))';end
 if ~ok,continue,end
 ar=abs(sum(cross2(pts,circshift(pts,-1,1))))/2;le=vecnorm(pts-circshift(pts,-1,1),2,2);
 if ar<=.67*nnz(m)||ar>=1.48*nnz(m)||min(le)<.24*pitch||max(le)>2.2*pitch,continue,end
 pts=canonical(pts+center);d=shoulder(pts,[.06 .13 .20 .80 .87 .94],dist,pitch);
 score=(a(7)+b(7))/pitch-.8*abs(log(ar/nnz(m)))-12*mean(min(d(:)/pitch,.25))-5*max(mean(d,2)/pitch)-10*jigsaw_auto.geometry.PieceGeometry.fit(m,pts);
 if score>best,best=score;q=pts;end
end
end
function M=metric(q)
a=(q(2,:)-q(1,:)+q(3,:)-q(4,:))/2;b=(q(4,:)-q(1,:)+q(3,:)-q(2,:))/2;B=[a' b'];M=B*B';
end
function [Ms,e]=plane(qs,c,quality)
n=size(qs,3);Ms=[];e=[];if n<7,return,end
Z=[ones(n,1),(c-mean(c,1))./max(1,max(c)-min(c))];Y=zeros(n,3);
for i=1:n,M=jigsaw_auto.geometry.PieceGeometry.metric(qs(:,:,i));[V,D]=eig(M);U=V*diag(log(max(diag(D),1e-5)))*V';Y(i,:)=[U(1,1) U(1,2) U(2,2)];end
s=RandStream('mt19937ar','Seed',312);best=-inf;med=inf;B=[];
for i=1:150
 j=randperm(s,n,3);if abs(det(Z(j,:)))<.025,continue,end
 b=Z(j,:)\Y(j,:);v=vecnorm(Y-Z*b,2,2);k=nnz(v<.30);
 if k>best||(k==best&&median(v)<med),best=k;med=median(v);B=b;end
end
if isempty(B),return,end
for i=1:6
 e=vecnorm(Y-Z*B,2,2);w=sqrt(min(1,.18./max(e,.001)).*exp(-min(quality(:),1)*3));B=(Z.*w)\(Y.*w);
end
e=vecnorm(Y-Z*B,2,2);if mean(e<.33)<.62||median(e)>.23,e=[];return,end
pred=Z*B;Ms=zeros(2,2,n);
for i=1:n,v=pred(i,:);Ms(:,:,i)=expm([v(1),v(2);v(2),v(3)]);end
end
function [q,f]=constrain(m,old,M)
A=sqrtm(M);[y,x]=find(m);c=[mean(x)-1 mean(y)-1];p=sqrt(nnz(m));dist=jigsaw_auto.pixels.distance(~m)-jigsaw_auto.pixels.distance(m);[uv,l]=stencil();t=[linspace(.025,.18,5) linspace(.82,.975,5)]';s=shouldpoints(t);cc=(A\(mean(old,1)-c)')';v=A\(old(2,:)-old(1,:))';theta=atan2(v(2),v(1));angles=0:pi/12:pi/2-pi/12;
seeds=[repmat([0 0;max(-.22,min(.22,cc))],numel(angles),1) repelem(angles(:),2) ones(2*numel(angles),1)];
seeds=[seeds;max(-.25,min(.25,cc)) mod(theta,pi/2) 1];
maskGrid=griddedInterpolant(double(m),'linear','none');
distGrid=griddedInterpolant(double(dist),'linear','none');
fun=@(z) constrainedScore(z,A,c,p,maskGrid,distGrid,uv,l,s);[z,f]=multi(fun,seeds,[-.28 -.28 -.30 .84],[.28 .28 1.87 1.16],3,28);
[B,ct]=constrainedMake(z,A,c);q=canonical(corners()*B'+ct);
end
function [q,f,before]=optimize(m,q,M)
[y,x]=find(m);c=[mean(x)-1 mean(y)-1];p=sqrt(nnz(m));d=jigsaw_auto.pixels.distance(~m)-jigsaw_auto.pixels.distance(m);[uv,l]=stencil();s=shouldpoints([linspace(.025,.20,12) linspace(.80,.975,12)]');z0=(q-c)/p;seed=params(q,c,p);seeds=zeros(17,6);seeds(1,:)=seed;
for i=1:4,a=q;a(i,:)=q(mod(i-2,4)+1,:)+q(mod(i,4)+1,:)-q(mod(i+1,4)+1,:);seeds(i+1,:)=params(a,c,p);end
A=eye(2);if ~isempty(M),A=sqrtm(M/p^2);end
cursor=5;
for a=0:pi/12:pi/2-pi/12
 for scale=[.95 1.05],B=A*[cos(a) -sin(a);sin(a) cos(a)]*scale;cursor=cursor+1;seeds(cursor,:)=[0 0 reshape(B',1,4)];end
end
% Construct interpolants once per piece, outside the line searches.
maskGrid=griddedInterpolant(double(m),'linear','none');
distGrid=griddedInterpolant(double(d),'linear','none');
fun=@(z) affineScore(z,z0,c,p,maskGrid,distGrid,uv,l,s,M);before=fun(seed);
[z,f]=multi(fun,seeds,[-.35 -.35 -1.6 -1.6 -1.6 -1.6],[.35 .35 1.6 1.6 1.6 1.6],5,40);B=reshape(z(3:6),2,2)';q=canonical((corners()*B'+z(1:2))*p+c);
end
function f=loss(m,q,M)
p=sqrt(nnz(m));d=jigsaw_auto.pixels.distance(~m)-jigsaw_auto.pixels.distance(m);e=shoulder(q,[linspace(.025,.18,10) linspace(.82,.975,10)],d,-p);f=3*jigsaw_auto.geometry.PieceGeometry.fit(m,q)+13*mean(min(abs(e(:))/p,.35));if ~isempty(M),f=f+2.5*norm(jigsaw_auto.geometry.PieceGeometry.metric(q)-M,'fro')/norm(M,'fro');end
end
end
end
function H=homog(src,q)
u=src(:,1);v=src(:,2);x=q(:,1);y=q(:,2);o=ones(4,1);z=zeros(4,1);
A=[u v o z z z -u.*x -v.*x;z z z u v o -u.*y -v.*y];
if rcond(A)<1e-12,H=[];return,end
H=reshape([A\[x;y];1],3,3)';
end
function [x,y]=map(H,p)
z=H*[p';ones(1,size(p,1))];x=z(1,:)./z(3,:);y=z(2,:)./z(3,:);
end
function [uv,labels]=stencil()
persistent pts lab
if isempty(pts)
 [x,y]=meshgrid(linspace(-.39,1.39,47));
 req=x>=.025&x<=.975&y>=.025&y<=.975;
 notches=((x<.36|x>.64)&y>.18&y<.82)|((y<.36|y>.64)&x>.18&x<.82);
 req=(req&~notches)|(x>.36&x<.64&y>.36&y<.64);
 outside=x<-.025|x>1.025|y<-.025|y>1.025;
 tabs=((x<0|x>1)&y>.14&y<.86&x>-.38&x<1.38)|((y<0|y>1)&x>.14&x<.86&y>-.38&y<1.38);
 sel=req|(outside&~tabs);pts=[x(sel),y(sel)];lab=req(sel);
end
uv=pts;labels=lab;
end
function y=smoothwrap(x,s)
r=ceil(4*s);w=exp(-(-r:r).^2/(2*s*s));w=w/sum(w);y=zeros(size(x));for k=-r:r,y=y+w(k+r+1)*circshift(x,k,1);end
end
function a=turn(p,k)
v=p-circshift(p,k,1);w=circshift(p,-k,1)-p;a=atan2(cross2(v,w),sum(v.*w,2));
end
function z=cross2(a,b),z=a(:,1).*b(:,2)-a(:,2).*b(:,1);end
function [n,r,e]=linefit(q)
c=mean(q,1);[~,~,V]=svd(q-c,0);n=[-V(2,1),V(1,1)];r=n*c';e=sqrt(mean(((q-c)*n').^2));
end
function q=canonical(q)
if isempty(q),return,end
if sum(cross2(q,circshift(q,-1,1)))<0,q=q([1 4 3 2],:);end
[~,i]=min(sum(q,2));q=circshift(q,1-i,1);
end
function d=shoulder(q,t,img,cv)
v=circshift(q,-1,1)-q;x=q(:,1)+v(:,1)*t;y=q(:,2)+v(:,2)*t;d=interp2(double(img),x+1,y+1,'linear',cv);
end
function [B,ct]=constrainedMake(z,A,c)
ct=c+(A*z(1:2)')';B=A*[cos(z(3)) -sin(z(3));sin(z(3)) cos(z(3))]*z(4);
end
function f=constrainedScore(z,A,c,p,m,dist,uv,l,s)
[B,ct]=constrainedMake(z,A,c);v=samp(m,(uv-.5)*B'+ct,0);d=samp(dist,s*B'+ct,-p);f=3*(mean(1-v(l))+mean(v(~l)))+12*mean(min(abs(d)/p,.25))+.25*(z(4)-1)^2;
end
function z=params(q,c,p)
q=(q-c)/p;a=(q(2,:)-q(1,:)+q(3,:)-q(4,:))/2;b=(q(4,:)-q(1,:)+q(3,:)-q(2,:))/2;z=[mean(q,1) reshape([a' b']',1,4)];
end
function f=affineScore(z,z0,c,p,m,d,uv,l,s,M)
B=reshape(z(3:6),2,2)';dt=det(B);if dt<.55||dt>1.65,f=8+abs(dt-1);return,end
ab=vecnorm(B,2,1);ang=abs(dot(B(:,1),B(:,2))/prod(ab));if min(ab)<.5||max(ab)>1.75||ang>.65,f=8+ang;return,end
v=samp(m,((uv-.5)*B'+z(1:2))*p+c,0);
e=samp(d,(s*B'+z(1:2))*p+c,-p);
ct=corners()*B'+z(1:2);
idx=[1 4 3 2;2 1 4 3;3 2 1 4;4 3 2 1];
x=sort(hypot(ct(:,1)-reshape(z0(idx),4,4),ct(:,2)-reshape(z0(idx+4),4,4)),1);
er=min(mean(x(1:3,:),1));
f=4*er+3*(mean(1-v(l))+mean(v(~l)))+13*mean(min(abs(e)/p,.35))+.2*abs(log(dt));
if ~isempty(M),N=M/p^2;f=f+2.5*norm(B*B'-N,'fro')/norm(N,'fro');end
end
function a=samp(grid,p,cv)
a=grid(p(:,2)+1,p(:,1)+1);a(isnan(a))=cv;
end
function c=corners(),c=[-.5 -.5;.5 -.5;.5 .5;-.5 .5];end
function s=shouldpoints(t),s=[t zeros(size(t));ones(size(t)) t;t ones(size(t));zeros(size(t)) t]-.5;end
function [z,f]=multi(fun,seeds,lo,hi,k,it)
% Bounded derivative-free direction-set search, no Optimization Toolbox.
vals=arrayfun(@(i)fun(seeds(i,:)),1:size(seeds,1));[~,idx]=sort(vals);f=inf;z=seeds(idx(1),:);
for j=idx(1:min(k,end))
 x=max(lo,min(hi,seeds(j,:)));v=fun(x);dirs=eye(numel(x));
 for i=1:it
  old=x;oldv=v;largest=0;big=1;
  for a=1:size(dirs,1)
   [xx,vv]=lineSearch(fun,x,dirs(a,:),lo,hi);
   if v-vv>largest,largest=v-vv;big=a;end
   if vv<v,x=xx;v=vv;end
  end
  delta=x-old;if norm(delta)<.002||abs(oldv-v)<.001,break,end
  [xx,vv]=lineSearch(fun,x,delta,lo,hi);if vv<v,dirs(big,:)=delta/norm(delta);x=xx;v=vv;end
 end
 if v<f,z=x;f=v;end
end
end
function [x,v]=lineSearch(fun,x,d,lo,hi)
idx=abs(d)>1e-10;if ~any(idx),v=fun(x);return,end
a=(lo(idx)-x(idx))./d(idx);b=(hi(idx)-x(idx))./d(idx);l=max(min(a,b));h=min(max(a,b));v=fun(x);if h-l<1e-5,return,end
[t,w]=fminbnd(@(t)fun(max(lo,min(hi,x+t*d))),l,h,optimset('TolX',.002,'Display','off'));if w<v,x=max(lo,min(hi,x+t*d));v=w;end
end
