function [med,trim,arc,context,shape]=photoEvidence(frames,advance,live)
if nargin<3,live=[];end
if nargin<2,advance=@(~)[];end
advance(.24);
% Multi-hypothesis measured seam evidence: contour, opponent chroma,
% glare-invariant hue, multi-depth structure and reciprocal rank.
N=4*numel(frames(1).im);Z=zeros(N,N,7);R=Z;raw=cell(7,1);
raw{1}=profileCost(frames(1),1);raw{2}=profileCost(frames(1),2);
raw{3}=profileCost(frames(1),3);raw{4}=profileCost(frames(2),3);
raw{5}=profileCost(frames(2),1);raw{6}=profileCost(frames(3),1);
raw{7}=arcInvariant(frames(1));
for i=1:7
 C=raw{i};Z(:,:,i)=normalize(C);[~,order]=sort(C,2);rank=zeros(N);
 for j=1:N,rank(j,order(j,:))=1:N;end
 R(:,:,i)=.5*(log(1+rank)+log(1+rank'));
end
med=.55*median(Z,3)+.3*median(R,3);Z=sort(Z,3);R=sort(R,3);trim=.55*mean(Z(:,:,1:4),3)+.3*mean(R(:,:,1:4),3);
arc=zeros(N);context=arc;shape=arc;
for j=1:3
 [A,~,~,~]=jigsaw_auto.matching.match(frames(j).im,frames(j).mask,'arc',@(x)advance(.28+.03*(j-1+x)),live);
 arc=arc+normalize(A)/3;context=context+normalize(contextCost(frames(j)))/3;
 shape=shape+normalize(engage(frames(j).mask))/3;
end
end
function C=normalize(C),C=C/max(eps,median(C(isfinite(C))));end
function [P,V,F,T]=describe(frame,mode)
 N=4*numel(frame.im);
 if mode==1,x=51:131;dep=4:13;sigma=1;else,x=46:136;if mode==2,dep=2:7;sigma=.75;else,dep=[4 7 10 13];sigma=1;end,end
 W=numel(x);P=zeros(N,W);V=zeros(N,W,3);F=zeros(N,1);T=F;Q=zeros(N,W,3);
 for i=1:numel(frame.im)
  a=frame.im{i};m=frame.mask{i};
  for k=1:4
   j=4*(i-1)+k;y=zeros(1,W);for v=1:W,z=find(m(:,x(v)),1);if isempty(z),z=41;end;y(v)=z;end
   n=numel(dep);val=zeros(W,3,n);
   if mode~=1
    % The deeper profile requires a four-pixel interior beyond the cut.
    depth=2+(mode==3)*2;
    interior=jigsaw_auto.pixels.distance(~m)>=depth;
    if ~any(interior(:))
     error('jigsaw_auto:InsufficientInterior', ...
      'Piece %d has no usable interior at %d pixels. Check the detected outline or use a clearer photo.',i,depth);
    end
    [~,idx]=jigsaw_auto.pixels.distance(interior);
   end
   for d=1:n
    ix=sub2ind([181 181],min(181,y+dep(d)),x);if mode~=1,ix=idx(ix);end
    for ch=1:3,b=a(:,:,ch);val(:,ch,d)=b(ix)';end
   end
   if mode==3
    vv=smoothDim(val,1);v=mean(vv(:,:,1:2),3);s=(mean(vv(:,:,3:4),3)-v)/6;v=max(0,min(1,v-2.5*s));Q(j,:,:)=reshape(s-mean(s,2),1,W,3);
   else
    v=gs(median(val,3),sigma);
   end
   V(j,:,:)=reshape(v,1,W,3);P(j,:)=(41-y)/100;F(j)=jigsaw_auto.assembly.qtl(abs(P(j,:)),.85)*100;T(j)=0;if F(j)>=5.5,T(j)=2*(jigsaw_auto.assembly.qtl(P(j,:),.9)>-jigsaw_auto.assembly.qtl(P(j,:),.1))-1;end
   a=rot90(a);m=rot90(m);
  end
 end
 if mode==3,V=cat(3,V,Q);end
end
function y=smoothDim(x,s)
 y=zeros(size(x));for k=1:size(x,3),y(:,:,k)=gs(x(:,:,k),s);end
end
function y=gs(x,s)
 r=ceil(4*s);w=exp(-(-r:r).^2/(2*s^2));w=w/sum(w);y=conv2(jigsaw_auto.pixels.surround(x,[r 0],'replicate'),w','valid');
end
function C=profileCost(frame,mode)
 [P,V,F,T]=describe(frame,mode);N=numel(F);C=inf(N);W=size(P,2);
 if mode==1,u=9:73;shifts=-6:3:6;elseif mode==2,u=8:84;shifts=-6:2:6;else,u=10:82;shifts=-7:7;end
 % Process all opposing edges together. Each gradient is filtered once
 % per edge and shift, independent of the number of candidate partners.
 rgb=V(:,:,1:3);lum=mean(rgb,3);ch=rgb-lum;
 hue=ch./(vecnorm(ch,2,3)+.04+.025*(mode==2));
 penalty=.8*(T==T'|T==0|T'==0);
 best=inf(N);
 if mode==3,G=gradients(ch(:,u,:),hue(:,u,:),lum(:,u));end
 for shift=shifts
  v=W+1-(u+shift);Y=ch(:,v,:);dy=diff(Y,1,2);
  if mode==3
   H=gradients(Y,hue(:,v,:),lum(:,v));
   den=sum(G.^2,2)+sum(H.^2,2)';
   gr=max(0,den-2*G*H')./(den+.06);
  end
  for i=1:N
   d=P(i,u)+P(:,v);off=max(-.04,min(.04,median(d,2)));
   shape=mean(abs(d-off),2)+.35*abs(off);
   c=mean(vecnorm(ch(i,u,:)-Y,2,3),2);
   d=lum(i,u)-lum(:,v);md=median(d,2);
   ll=mean(abs(d-md),2)+.15*abs(md);
   if mode==1
    g=mean(vecnorm(diff(ch(i,u,:),1,2)-dy,2,3),2);
    shape=shape+.025*abs(shift)/3;
    obj=4*shape+5*c+1.2*ll+3*g;
    score=2*shape+7*c+1.2*ll+2*g+penalty(:,i);
   else
    h=mean(vecnorm(hue(i,u,:)-hue(:,v,:),2,3),2);
    if mode==2
     score=2.5*shape+2.8*c+1.4*h+1.1*ll+.015*abs(shift)+penalty(:,i);
    else
     normal=mean(vecnorm(V(i,u,4:6)+V(:,v,4:6),2,3),2);
     score=.38*(shape*100/8)+3.4*c+.7*h+1.1*ll+.38*gr(i,:)'+2*normal+.012*abs(shift)+penalty(:,i);
    end
    obj=score;
   end
   take=obj<best(:,i);best(take,i)=obj(take);C(take,i)=score(take);
  end
 end
 C=(C+C')/2;id=ceil((1:N)/4);C(id==id')=inf;
end
function G=gradients(c,h,l)
 n=size(c,1);w=size(c,2);
 z=reshape(permute(cat(3,c,.15*h,.5*l),[2 1 3]),w,[]);
 G=zeros(n,21*w);k=0;
 for sigma=[1.2 2.5 5]
  a=gs(z,sigma);
  b=sigma*[a(2,:)-a(1,:);(a(3:end,:)-a(1:end-2,:))/2;a(end,:)-a(end-1,:)];
  G(:,k+(1:7*w))=reshape(permute(reshape(b,w,n,7),[2 1 3]),n,[]);
  k=k+7*w;
 end
end
function C=arcInvariant(frame)
 [~,f,t,E]=jigsaw_auto.matching.match(frame.im,frame.mask,'arc',[]);N=numel(f);V=zeros(N,121,3);P=zeros(N,121,2);
 for i=1:numel(frame.im)
  a=frame.im{i};m=frame.mask{i};
  for k=1:4
   j=4*(i-1)+k;p=E(j).p;der=[p(2,:)-p(1,:);(p(3:end,:)-p(1:end-2,:))/2;p(end,:)-p(end-1,:)];der=der./max(1e-6,vecnorm(der,2,2));normal=[-der(:,2) der(:,1)];[~,ix]=jigsaw_auto.pixels.distance(jigsaw_auto.pixels.distance(~m)>=4);val=zeros(121,3,2);
   depths=[4 7];for d=1:2,z=max(1,min(181,round(p+depths(d)*normal)+1));id=ix(sub2ind([181 181],z(:,2),z(:,1)));for ch=1:3,b=a(:,:,ch);val(:,ch,d)=b(id);end,end
   V(j,:,:)=reshape(gs(mean(val,3),1.1),1,121,3);P(j,:,:)=reshape(p,1,121,2);a=rot90(a);m=rot90(m);
  end
 end
 C=inf(N);u=13:109;
 lum=mean(V,3);ch=V-lum;mag=vecnorm(ch,2,3);hue=ch./(mag+.025);
 best=inf(N);penalty=.6*(t==t'|t==0|t'==0);
 for sh=-6:2:6
  v=122-(u+sh);Y=ch(:,v,:);dy=diff(Y,1,2);Q=reshape([180 80],1,1,2)-P(:,v,:);
  for i=1:N
   dd=P(i,u,:)-Q;delta=max(-4,min(4,median(dd,2)));
   shape=mean(min(vecnorm(dd-delta,2,3),15),2)/8+.035*vecnorm(delta,2,3);
   c=mean(min(vecnorm(ch(i,u,:)-Y,2,3),.5),2);
   w=sqrt(mag(i,u).*mag(:,v));
   h=mean(vecnorm(hue(i,u,:)-hue(:,v,:),2,3).*min(1,w/.08),2);
   dl=lum(i,u)-lum(:,v);md=median(dl,2);
   ll=mean(abs(dl-md),2)+.18*abs(md);
   g=mean(vecnorm(diff(ch(i,u,:),1,2)-dy,2,3),2);
   obj=.35*shape+3.5*c+1.25*h+1.5*ll+3*g+.008*abs(sh);
   score=.15*shape+4.5*c+1.7*h+1.5*ll+3*g+penalty(:,i);
   take=obj<best(:,i);best(take,i)=obj(take);C(take,i)=score(take);
  end
 end
 C=(C+C')/2;id=ceil((1:N)/4);C(id==id')=inf;
end
function C=contextCost(frame)
 N=4*numel(frame.im);Z=zeros(N,85,12);F=zeros(N,85);
 for i=1:numel(frame.im)
  a=frame.im{i};m=frame.mask{i};
  for k=1:4
   j=4*(i-1)+k;v=a.*m;v0=band(v,m,44:56);v1=band(v,m,57:70);v2=band(v,m,71:85);rgb=max(0,min(1,v0-.3*(v1-v0)));c=rgb-mean(rgb,2);h=c./(vecnorm(c,2,2)+.08);Z(j,:,:)=reshape([c .15*h .6*(v1-mean(v1,2)) .3*(v2-mean(v2,2))],1,85,12);F(j,:)=mean(rgb,2)';a=rot90(a);m=rot90(m);
  end
 end
 C=inf(N);u=7:79;
 for sh=[-4 0 4]
  v=86-(u+sh);B=Z(:,v,:);db=diff(B,1,2);
  for i=1:N
   d=F(i,u)-F(:,v);md=median(d,2);
   ll=mean(abs(d-md),2)+.22*abs(md);
   c=mean(vecnorm(Z(i,u,:)-B,2,3),2);
   g=mean(vecnorm(diff(Z(i,u,:),1,2)-db,2,3),2);
   C(:,i)=min(C(:,i),2.2*c+ll+3*g+.01*abs(sh));
  end
 end
 C=(C+C')/2;id=ceil((1:N)/4);C(id==id')=inf;
end
function v=band(a,m,rows)
 w=gs(sum(m(rows,:),1)',4);s=squeeze(sum(a(rows,:,:),1));v=gs(s,4)./max(w,1e-6);v=v(49:133,:);
end
function C=engage(masks)
 N=4*numel(masks);P=zeros(N,81,101);O=P;
 for i=1:numel(masks),m=masks{i};for r=1:4,j=4*(i-1)+r;s=jigsaw_auto.pixels.distance(~m)-jigsaw_auto.pixels.distance(m);P(j,:,:)=reshape(max(-8,min(8,s(1:81,41:141)))/8,1,81,101);O(j,:,:)=reshape(m(1:81,41:141),1,81,101);m=rot90(m);end,end
 A=reshape(P(:,9:2:73,9:2:93),N,[]);AA=reshape(O(:,9:2:73,9:2:93),N,[]);B=P(:,end:-1:1,end:-1:1);BB=O(:,end:-1:1,end:-1:1);C=inf(N);an=sum(AA,2);n=size(A,2);
 for dy=-6:2:6
  for dx=-6:2:6
  b=reshape(B(:,(9:2:73)+dy,(9:2:93)+dx),N,[]);bb=reshape(BB(:,(9:2:73)+dy,(9:2:93)+dx),N,[]);
  d=(sum(A.^2,2)+sum(b.^2,2)'+2*A*b')/n;inter=AA*bb';void=n-an-sum(bb,2)'+inter;C=min(C,d+1.5*(inter+void)/n+.006*(abs(dx)+abs(dy)));
  end
 end
 C=(C+C')/2;id=ceil((1:N)'/4);C(id==id')=inf;
end
