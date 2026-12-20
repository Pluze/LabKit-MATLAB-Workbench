classdef RegionLayout
% Explicit four-piece junction factors (not just edge pair sums).
methods (Static)
function Z=features(im,m)
n=numel(im);Z=zeros(4*n,4,5);corners=[40 40;140 40;140 140;40 140];[X,Y]=meshgrid(5:26);
for i=1:n
 for k=0:3
 a=rot90(im{i},k);b=rot90(m{i},k);j=4*(i-1)+k+1;
 for c=1:4
  x=corners(c,1);y=corners(c,2);sx=2*(x==40)-1;sy=2*(y==40)-1;ix=x+sx*X+1;iy=y+sy*Y+1;idx=sub2ind([181 181],iy,ix);valid=b(idx);idx=idx(valid);
  if numel(idx)<30,continue,end
  U=[ones(nnz(valid),1) sx*X(valid)/20 sy*Y(valid)/20];v=reshape(a,[],3);v=v(idx,:);F=[v-mean(v,2) .35*mean(v,2)];beta=U\F;r=F-U*beta;w=1./sqrt(1+(vecnorm(r,2,2)/.11).^2);beta=(U.*w)\(F.*w);conf=1/(1+4*mean(vecnorm(r,2,2)));Z(j,c,:)=reshape([max(-.7,min(.7,beta(1,:))),conf],1,1,5);
 end
 end
end
end
function [region,closure]=factors(L,Z,T,ok)
[R,K]=size(L);region=zeros(R-1,K-1);closure=region;N=size(Z,1);
a=L(1:end-1,1:end-1);b=L(1:end-1,2:end);c=L(2:end,1:end-1);d=L(2:end,2:end);
u=reshape(Z(a(:),3,:),[],5);v=reshape(Z(b(:),4,:),[],5);w=reshape(Z(c(:),2,:),[],5);z=reshape(Z(d(:),1,:),[],5);confidence=min([u(:,5) v(:,5) w(:,5) z(:,5)],[],2);
q=vecnorm(u(:,1:4)-z(:,1:4),2,2)+vecnorm(v(:,1:4)-w(:,1:4),2,2);mix=vecnorm(u(:,1:4)+z(:,1:4)-v(:,1:4)-w(:,1:4),2,2);
region(:)=confidence.*(min(q,.8)+.5*min(mix,.8));
s=zeros(numel(a),3);valid=true(numel(a),1);pairs={a,b;b,d;c,d;a,c};gs=[1 2 1 2];
for k=1:4
 g=gs(k);u=pairs{k,1};v=pairs{k,2};h=4*floor((u(:)-1)/4)+mod(u(:)-1+g,4)+1;j=4*floor((v(:)-1)/4)+mod(v(:)-1+g+2,4)+1;ix=sub2ind([N N],h,j);valid=valid&ok(ix);t=reshape(T,[],3);t=t(ix,:);R0=[cos(g*pi/2) -sin(g*pi/2);sin(g*pi/2) cos(g*pi/2)];s=s+(2*(k<=2)-1)*[t(:,1:2)*R0' 50*t(:,3)];
end
closure(:)=valid.*min(vecnorm(s,2,2)/7,2);
end
function [L,trace]=optimize(L,C,f,Z,T,ok,passes,weight)
if nargin<8,weight=.65;end
[R,K]=size(L);N=numel(f);[S,B]=jigsaw_auto.assembly.layoutModel(L,C,f,.5);best=score(L);trace=zeros(1,passes+1);trace(1)=best;
for pass=1:passes
 changed=false;shapes=[1 1;1 2;2 1;2 2;1 3;3 1;2 3;3 2];
 for sh=1:size(shapes,1)
  h=shapes(sh,1);w=shapes(sh,2);
  for y=1:R-h+1
   for x=1:K-w+1
    for yy=y:R-h+1
     for xx=1:K-w+1
   if ~(y+h<=yy||x+w<=xx||xx+w<=x)||y==yy&&xx<=x,continue,end
   a=L(y:y+h-1,x:x+w-1);d=L(yy:yy+h-1,xx:xx+w-1);turns=[0 2];if h==w,turns=0:3;end
   for r=turns
    V=L;aa=rot90(a,r);dd=rot90(d,-r);V(yy:yy+h-1,xx:xx+w-1)=4*floor((aa-1)/4)+mod(aa-1+r,4)+1;V(y:y+h-1,x:x+w-1)=4*floor((dd-1)/4)+mod(dd-1-r,4)+1;e=score(V);
    if e<best-1e-8,L=V;best=e;changed=true;end
   end
     end
    end
   end
  end
 end
 for i=1:numel(L)
  a=L(i);for r=0:3,V=L;V(i)=4*floor((a-1)/4)+r+1;e=score(V);if e<best-1e-8,L=V;best=e;changed=true;end,end
 end
 trace(pass+1)=best;if ~changed,trace=trace(1:pass+1);break,end
end
 function e=score(A)
  u=A(:,1:end-1);v=A(:,2:end);e=sum(S{2}(sub2ind([N N],u(:),v(:))));u=A(1:end-1,:);v=A(2:end,:);e=e+sum(S{3}(sub2ind([N N],u(:),v(:))))+sum(B(sub2ind(size(B),(1:R*K)',A(:))));
  [p,q]=jigsaw_auto.assembly.RegionLayout.factors(A,Z,T,ok);e=e+weight*sum(p(:))+.15*sum(q(:));
 end
end
function e=scoreAll(A,C,f,Z,T,ok,model)
[R,K]=size(A);N=numel(f);[S,B]=jigsaw_auto.assembly.layoutModel(A,C,f,.5);
u=A(:,1:end-1);v=A(:,2:end);e=sum(S{2}(sub2ind([N N],u(:),v(:))));u=A(1:end-1,:);v=A(2:end,:);e=e+sum(S{3}(sub2ind([N N],u(:),v(:))))+sum(B(sub2ind(size(B),(1:R*K)',A(:))));
[p,~]=jigsaw_auto.assembly.RegionLayout.factors(A,Z,T,ok);v=jigsaw_auto.matching.ArtworkPrior.cost(A,model);e=e+3*sum(p(:))+2*sum(v(:));
end
end
end
