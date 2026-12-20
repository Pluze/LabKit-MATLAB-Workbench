classdef Registration
% Full contour signed-distance registration, continuous translation/rotation.
% Coordinates are zero-based in the normalized 181x181 patch.
methods (Static)
function [D,P]=fields(m)
n=numel(m);D=cell(4*n,1);P=D;
for i=1:n
 for k=0:3
  j=4*(i-1)+k+1;a=rot90(m{i},k);d=jigsaw_auto.pixels.gaussian(jigsaw_auto.pixels.distance(~a)-jigsaw_auto.pixels.distance(a),.65,'Padding','replicate');
  [gx,gy]=gradient(d);b=jigsaw_auto.pixels.boundaries(a,8,'noholes');if isempty(b),D{j}=d;P{j}=zeros(0,2);continue,end
  [~,v]=max(cellfun(@(p)size(p,1),b));p=fliplr(b{v})-1;ix=sub2ind(size(a),p(:,2)+1,p(:,1)+1);g=[gx(ix),gy(ix)];p=p-g.*d(ix)./max(.1,sum(g.^2,2));
  p=p(p(:,1)>=47&p(:,1)<=133&p(:,2)<78,:)-[90 40];D{j}=d;P{j}=p(1:2:end,:);
 end
end
end
function [q,z,initial]=pair(D,P,i,j)
A=P{i};B=-P{j};z=zeros(1,3);initial=20;if size(A,1)<20||size(B,1)<20,q=20;return,end
bound=[7 7 .075];opts=optimset('Display','off','MaxIter',65,'MaxFunEvals',130,'TolX',1e-3);
% Bounded transform; repeated initial steps prevent degenerate tiny simplex.
r0=res(z);initial=loss(r0);best=inf;start=zeros(1,3);for dx=[-4 0 4],for dy=[-4 0 4],v=[dx dy 0];e=loss(res(v))+.045*norm(v(1:2));if e<best,best=e;start=v;end,end,end
anchor=atanh(start./bound);u=fminsearch(@obj,[1 1 1],opts);z=bound.*tanh(u-[1 1 1]+anchor);
r=res(z);if loss(r)>initial,z=zeros(1,3);r=r0;end
q=loss(r)+.045*norm(z(1:2))+.8*abs(z(3));
 function r=res(z)
  R=rot(z(3));t=z(1:2);
  r=[sample(D{i},B*R'+t);sample(D{j},-(A-t)*R)];
 end
 function c=obj(u)
  v=bound.*tanh(u-[1 1 1]+anchor);r=res(v);c=mean(2.25*(sqrt(1+(r/1.5).^2)-1))+.0004*sum(v(1:2).^2)+v(3)^2*4;
 end
end
function [Q,T,ok,D,P]=matrix(m,C,typ,progress)
if nargin<4,progress=@(~)[];end
[D,P]=jigsaw_auto.geometry.Registration.fields(m);N=numel(D);v=C;good=typ(:)*typ(:)'<0&isfinite(C);v(~good)=inf;
[~,ix]=mink(v,min(14,N),2);ok=false(N);ok(sub2ind([N N],repmat((1:N)',1,size(ix,2)),ix))=true;ok=(ok|ok')&good;Q=nan(N);T=zeros(N,N,3);[a,b]=find(triu(ok,1));
for k=1:numel(a)
 i=a(k);j=b(k);[q,z]=jigsaw_auto.geometry.Registration.pair(D,P,i,j);Q(i,j)=q;Q(j,i)=q;T(i,j,:)=reshape(z,1,1,3);T(j,i,:)=reshape([z(1:2)*rot(z(3)),-z(3)],1,1,3);
 if mod(k,300)==0,progress(sprintf('Subpixel contour registrations: %d/%d',k,numel(a)));end
end
med=median(Q(isfinite(Q)));if isempty(med)||med<=eps,med=1;end;Q=Q/med;Q(~isfinite(Q))=1.7;Q(~isfinite(C))=inf;
end
end
end
function v=loss(r),v=sqrt(mean(2.25*(sqrt(1+(r/1.5).^2)-1)));end
function v=sample(d,p),x=max(1,min(181,p(:,1)+91));y=max(1,min(181,p(:,2)+41));% Direct bilinear sampling on the fixed normalized pixel grid.
ix=min(180,floor(x));iy=min(180,floor(y));u=x-ix;w=y-iy;k=iy+181*(ix-1);
v=(1-w).*((1-u).*d(k)+u.*d(k+181))+w.*((1-u).*d(k+1)+u.*d(k+182));end
function R=rot(a),R=[cos(a) -sin(a);sin(a) cos(a)];end
