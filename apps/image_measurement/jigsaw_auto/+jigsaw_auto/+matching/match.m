function [C,f,t,E]=match(im,mask,mode,advance,live)
if nargin<5,live=[];end
% Pass [] as the fourth input to extract descriptors without pair costs.
% Four directed edges per entity, in top/right/bottom/left order.
n=numel(im);N=4*n;E=struct('p',{},'color',{},'sdf',{},'flat',{},'type',{},'length',{});f=zeros(N,1);t=f;
for k=1:n
 a=im{k};m=mask{k};
 for r=1:4
  j=4*(k-1)+r;
  if strcmp(mode,'profile')
   xs=51:131;yy=zeros(1,81);for x=1:81,v=find(m(:,xs(x)),1);if isempty(v),v=41;end;yy(x)=v;end
   pr=(41-yy)/100;co=zeros(81,3);for d=[3 4 6],ix=sub2ind([181 181],min(181,yy+d),xs);for ch=1:3,b=a(:,:,ch);co(:,ch)=co(:,ch)+b(ix)'/3;end,end
   fl=jigsaw_auto.assembly.qtl(abs(pr),.85)*100;ty=0;if fl>=5.5,ty=2*(jigsaw_auto.assembly.qtl(pr,.9)>-jigsaw_auto.assembly.qtl(pr,.1))-1;end
   E(j)=struct('p',pr(:),'color',co,'sdf',[],'flat',fl,'type',ty,'length',0);
  else,E(j)=describe(a,m);
  end
  f(j)=E(j).flat;t(j)=E(j).type;a=rot90(a);m=rot90(m);
 end
end
% Callers requesting only descriptors can skip all pair comparisons.
if nargin>=4 && isempty(advance),C=[];return,end
if nargin<4,advance=@(~)[];end
C=inf(N);
for i=1:N
 if ~isempty(live)&&mod(i-1,4)==0
  idx=ceil(i/4);live('Scoring neighbours',im(idx:min(idx+8,n)));
 end
 advance(1-((N-i+1)/N)^2);
 for j=i+1:N
  if ceil(i/4)==ceil(j/4),continue,end
  if strcmp(mode,'profile')
   v=6*mean(abs(E(i).p+flipud(E(j).p)))+1.5*mean(vecnorm(E(i).color-flipud(E(j).color),2,2))+2*(t(i)==t(j)||t(i)==0||t(j)==0);
  else
   v=(arc(E(i),E(j))+arc(E(j),E(i)))/2;
  end
  C(i,j)=v;C(j,i)=v;
 end
end
end
function e=describe(a,m)
p=jigsaw_auto.geometry.PieceGeometry.contour(m);if isempty(p),error('Empty normalized contour');end
[~,i]=min(sum((p-[40 40]).^2,2));[~,j]=min(sum((p-[140 40]).^2,2));n=size(p,1);
q1=p(mod(i-1+(0:mod(j-i,n)),n)+1,:);q2=p(mod(i-1-(0:mod(i-j,n)),n)+1,:);if mean(q1(:,2))<mean(q2(:,2)),q=q1;else,q=q2;end
% One contour point cannot span a side. Only differences between rows
% measure arc length, even when both corners project onto one point.
L=[0;cumsum(vecnorm(diff(q,1,1),2,2))];
if L(end)<1
 error('jigsaw_auto:InvalidSide','The detected corners do not span a usable side. Check the piece outline.');
end
p=interp1(L,q,linspace(0,L(end),121)');w=exp(-(-4:4).^2/2);w=w/sum(w);p=conv2(jigsaw_auto.pixels.surround(p,[4 0],'replicate'),w','valid');der=[p(2,:)-p(1,:);(p(3:end,:)-p(1:end-2,:))/2;p(end,:)-p(end-1,:)];der=der./max(1e-6,vecnorm(der,2,2));normal=[-der(:,2) der(:,1)];
dist=jigsaw_auto.pixels.distance(~m);
if ~any(dist(:)>=2)
 error('jigsaw_auto:InsufficientInterior','No two-pixel interior for sampling. Check the piece outline.');
end
[~,near]=jigsaw_auto.pixels.distance(dist>=2);co=zeros(121,3,3);
for k=1:3
 d=[1.5 3 5];xy=max(1,min(181,round(p+d(k)*normal)+1));ix=near(sub2ind([181 181],xy(:,2),xy(:,1)));
 for ch=1:3,b=a(:,:,ch);co(:,ch,k)=b(ix);end
end
sdf=dist-jigsaw_auto.pixels.distance(m);sdf=max(-5,min(5,sdf(13:2:69,49:2:133)))/5;
flat=jigsaw_auto.assembly.qtl(abs(p(:,2)-40),.8);ty=0;if flat>=4.5,ty=2*(jigsaw_auto.assembly.qtl(40-p(:,2),.9)>-jigsaw_auto.assembly.qtl(40-p(:,2),.1))-1;end
e=struct('p',p,'color',median(co,3),'sdf',sdf,'flat',flat,'type',ty,'length',L(end));
end
function v=arc(a,b)
% Evaluate the five longitudinal offsets as pages of one array.
persistent rows offsets penalty
if isempty(rows)
 rows=(13:109)'+(-4:2:4);
 [dy,dx]=ndgrid(-1:1);
 offsets=zeros(numel(a.sdf),9);
 grid=reshape(numel(a.sdf):-1:1,size(a.sdf));
 for k=1:9
  shifted=circshift(grid,[dy(k) dx(k)]);
  offsets(:,k)=shifted(:);
 end
 penalty=.012*(abs(dx(:))+abs(dy(:)))';
end
p=a.p(13:109,:);c=a.color(13:109,:);
q=reshape(b.p(122-rows(:),:),97,5,2);
q=[180 80]-permute(q,[1 3 2]);
d=permute(reshape(b.color(122-rows(:),:),97,5,3),[1 3 2]);
dp=p-q;delta=max(-3,min(3,median(dp,1)));
pos=mean(min(vecnorm(dp-delta,2,2),20),1)/8+.08*vecnorm(delta,2,2);
geom=pos+.18*mean(vecnorm(diff(p)-diff(q,1,1),2,2),1)+.015*abs(a.length-b.length);
gain=max(.68,min(1.48,median((mean(c,2)+.04)./(mean(d,2)+.04),1)));
rgb=mean(min(vecnorm(c-gain.*d,2,2),.7),1);
chrom=mean(vecnorm(c./(sum(c,2)+.1)-d./(sum(d,2)+.1),2,2),1);
grad=mean(vecnorm(diff(c)-gain.*diff(d,1,1),2,2),1);
cost=geom+(2*rgb+chrom+.65*grad+.20*abs(log(gain)));
best=min(cost(:)'+.025*abs(-4:2:4));
occ=min(mean((a.sdf(:)+b.sdf(offsets)).^2,1)+penalty);
v=best+occ+.8*(a.type==b.type&&a.type~=0)+.9*(a.type==0||b.type==0);
end
