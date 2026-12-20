function [im,m,info]=bundle(L,im,m,D,P,ds,rep,progress)
% Joint continuous contour bundle adjustment, native MATLAB.
% Each source shares one bounded residual projective camera model. Each tile
% has a bounded SE(2) correction. Full symmetric contour residuals.
if nargin<8,progress=@(~)[];end
[R,K]=size(L);n=numel(L);ng=numel(ds);state=reshape(L',[],1);piece=ceil(state/4);
src=rep(:,1);cent=zeros(n,2);axes=zeros(2,2,n);
for i=1:n
 d=ds(src(i));j=rep(i,2);cent(i,:)=d.centers(j,:);q=d.quad(:,:,j);V=[(q(2,:)-q(1,:)+q(3,:)-q(4,:))'/2,(q(4,:)-q(1,:)+q(3,:)-q(2,:))'/2];axes(:,:,i)=V/sqrt(max(abs(det(V)),1));
end
for g=1:ng
 ix=src==g;v=cent(ix,:);if isempty(v),continue,end;cent(ix,:)=(v-mean(v,1))/max([max(max(v,[],1)-min(v,[],1)),1]);
end
origin=100*[mod((0:n-1)',K),floor((0:n-1)'/K)];pairs=zeros(2*(2*n-R-K),4);count=0;
for y=1:R
 for x=1:K
 i=(y-1)*K+x;
 for g=1:2
  if g==1,dy=0;dx=1;else,dy=1;dx=0;end
  if y+dy>R||x+dx>K,continue,end;j=(y+dy-1)*K+x+dx;
  a=4*floor((state(i)-1)/4)+mod(state(i)-1+g,4)+1;b=4*floor((state(j)-1)/4)+mod(state(j)-1+g+2,4)+1;
  pairs(count+(1:2),:)=[i j a b;j i b a];count=count+2;
 end
 end
end
ne=size(pairs,1);pts=cell(ne,1);sz=zeros(ne,1);idx=cell(ne,1);
for k=1:ne
 p=P{pairs(k,3)};pts{k}=p(1:2:end,:);sz(k)=size(pts{k},1);i=pairs(k,1);j=pairs(k,2);a=src(piece(i));b=src(piece(j));idx{k}=unique([3*i-2:3*i,3*j-2:3*j,3*n+4*a-3:3*n+4*a,3*n+4*b-3:3*n+4*b]);
end
offset=[0;cumsum(sz)];total=offset(end);nn=3*n+4*ng;
prior=[repmat([.30;.30;15],n,1);repmat([18;18;28;28],ng,1)];
bound=[repmat([7;7;.09],n,1);repmat([.08;.08;.12;.12],ng,1)];
z=zeros(nn,1);trace=zeros(1,14);trace(1)=objective(z);history=1;
% Initialize the shared pixel geometry from independently registered relative
% poses. This is a weighted linear pose graph, followed by the full nonlinear
% contour bundle below.
A=zeros(3*ne/2,3*n);v=zeros(3*ne/2,1);weights=v;J0=[0 -1;1 0];
for e=1:2:ne
 i=pairs(e,1);j=pairs(e,2);a=pairs(e,3);b=pairs(e,4);g=mod(a-state(i),4);
 [q,t]=jigsaw_auto.geometry.Registration.pair(D,P,a,b);H=rot(-g*pi/2);row=zeros(3,3*n);row(1:2,3*i-2:3*i-1)=-H;row(1:2,3*j-2:3*j-1)=H;row(1:2,3*i)=-J0*[0;-50];row(1:2,3*j)=J0*[0;50];row(3,3*i)=-50;row(3,3*j)=50;
 rows=3*(e-1)/2+(1:3);A(rows,:)=row;v(rows)=[t(1);t(2);50*t(3)];weights(rows)=1/sqrt(1+q);
end
if ~isempty(A)
 pr=repmat([.24;.24;12],n,1);w=A.*weights;init=(w'*w+diag(pr.^2))\(w'*(v.*weights));candidate=z;candidate(1:3*n)=max(-bound(1:3*n),min(bound(1:3*n),init));q=objective(candidate);if q<trace(history),z=candidate;history=history+1;trace(history)=q;end
end

% Sparse block Jacobian: each seam depends on only two tiles and their cameras.
for it=1:12
 res=zeros(total+nn,1);ii=zeros(sum(sz.*cellfun(@numel,idx)),1);jj=ii;vv=ii;cursor=0;
 for e=1:ne
  ix=offset(e)+(1:sz(e));if isempty(ix),continue,end;r=residual(e,z);res(ix)=r;
  for k=idx{e}
   delta=.002;if k<=3*n&&mod(k,3)~=0,delta=.04;end;zz=z;zz(k)=zz(k)+delta;
   d=(residual(e,zz)-r)/delta;range=cursor+(1:numel(ix));ii(range)=ix(:);jj(range)=k;vv(range)=d;cursor=cursor+numel(ix);
  end
 end
 res(total+1:end)=prior.*z;J=[sparse(ii,jj,vv,total,nn);spdiags(prior,0,nn,nn)];w=1./sqrt(1+(res/1.5).^2);H=J'*spdiags(w,0,numel(w),numel(w))*J;step=-(H+.025*speye(nn))\(J'*(w.*res));best=trace(history);accepted=false;
 for scale=[1 .5 .25 .125 .0625]
  v=max(-bound,min(bound,z+scale*step));e=objective(v);if e<best-1e-8,z=v;best=e;accepted=true;break,end
 end
 history=history+1;trace(history)=best;progress(sprintf('Joint camera/contour refinement %d | residual %.4f',it,best));if ~accepted||norm(step)<1e-3,break,end
end
delta=reshape(z(1:3*n),3,[])';cam=reshape(z(3*n+1:end),4,[])';[X,Y]=meshgrid(0:180);grid=[X(:)-90 Y(:)-90];
for i=1:n
 p=piece(i);k=mod(state(i)-1,4);[M,v]=transform(i,z);T=rot(k*pi/2)*M;d=rot(k*pi/2)*(v-origin(i,:)') ;xy=(grid-d')/T'+90;xx=reshape(xy(:,1)+1,181,181);yy=reshape(xy(:,2)+1,181,181);
 mm=interp2(double(m{p}),xx,yy,'linear',0)>.5;a=zeros(size(im{p}));for ch=1:3,b=interp2(im{p}(:,:,ch),xx,yy,'linear',1);b(~mm)=1;a(:,:,ch)=b;end;im{p}=a;m{p}=mm;
end
info=struct('objective',trace(1:history),'camera',cam,'pose',reshape(delta,[K R 3]),'initial',trace(1),'final',trace(history));info.pose=permute(info.pose,[2 1 3]);
 function [M0,v0]=transform(idx0,z0)
  piece0=piece(idx0);group0=src(piece0);co=z0(3*n+4*group0-3:3*n+4*group0);uv=cent(piece0,:)';h0=co(3:4);den0=1+h0'*uv;
  Jac=(eye(2)+[co(1) co(2);co(2) -co(1)])/den0-uv*h0'/den0^2;V0=axes(:,:,piece0)\(Jac*axes(:,:,piece0));
  pose0=z0(3*idx0-2:3*idx0);M0=rot(pose0(3))*rot(-mod(state(idx0)-1,4)*pi/2)*V0;v0=origin(idx0,:)'+pose0(1:2);
 end
 function r0=residual(e0,z0)
  i0=pairs(e0,1);j0=pairs(e0,2);a0=pairs(e0,3);b0=pairs(e0,4);p0=pts{e0};[Amat,Aorigin]=transform(i0,z0);[Bmat,Borigin]=transform(j0,z0);
  p0=(p0-[0 50])*rot(mod(a0-1,4)*pi/2)';world=p0*Amat'+Aorigin';target=(world-Borigin')/Bmat'*rot(-mod(b0-1,4)*pi/2)'+[0 50];x0=max(1,min(181,target(:,1)+91));y0=max(1,min(181,target(:,2)+41));r0=interp2(D{b0},x0,y0,'linear');
 end
 function E0=objective(z0)
  rv=zeros(total+nn,1);for e0=1:ne,rv(offset(e0)+(1:sz(e0)))=residual(e0,z0);end;rv(total+1:end)=prior.*z0;E0=mean(2.25*(sqrt(1+(rv/1.5).^2)-1));
 end
end
function R=rot(a),R=[cos(a) -sin(a);sin(a) cos(a)];end
