function frames=photoFrames(ds,rep)
% Three observed geometry hypotheses in a common entity coordinate frame.
n=size(rep,1);frames=repmat(struct('im',{{}},'mask',{{}}),1,3);
for k=1:3,frames(k).im=cell(n,1);frames(k).mask=cell(n,1);end
for i=1:numel(ds)
 d=ds(i);cc=jigsaw_auto.pixels.components(d.sourceMask,4);cent=jigsaw_auto.pixels.centroids(cc,'Centroid');[H,pitch]=fitPlane(d.quad,size(d.image,[1 2]));a=d.image;O=[size(a,2)/2 size(a,1)/2];sc=max(size(a,[1 2]));
 for k=find(rep(:,1)==i)'
  j=rep(k,2);m=d.mask{j};rgb=d.im{j};q0=[40 40;140 40;140 140;40 140];
  [q,v,b]=jigsaw_auto.geometry.PieceGeometry.optimize(m,q0,[]);
  if v<b-.02,q=align(q,q0);[rgb,m]=jigsaw_auto.geometry.PieceGeometry.rectify(rgb,m,q);end
  frames(1).im{k}=rgb;frames(1).mask{k}=m;
  % Shared projective camera model; local pose estimated on a Euclidean plane.
  original=d.quad(:,:,j);c=d.centers(j,:);[mask,orig]=component(cc,cent,c);
  if isempty(mask),frames(2).im{k}=rgb;frames(2).mask{k}=m;frames(3).im{k}=rgb;frames(3).mask{k}=m;continue,end
  [rgb2,m2,q2]=globalFrame(a,mask,orig,c,original,H,pitch,O,sc);
  frames(2).quad{k}=q2;
  frames(2).im{k}=rgb2;frames(2).mask{k}=m2;
  % Image-edge reconstruction of bright material and cut boundaries.
  [crop,seed,origin]=expanded(a,mask,orig,c,pitch);
  [m3,q3]=repair(crop,seed);
  if isempty(q3),frames(3).im{k}=rgb;frames(3).mask{k}=m;else
   q3=align(q3+origin,original)-origin;
   frames(3).quad{k}=q3+origin;
   frames(3).outline{k}=jigsaw_auto.pixels.perimeter(m3);frames(3).origin{k}=origin;
   [frames(3).im{k},frames(3).mask{k}]=jigsaw_auto.geometry.PieceGeometry.rectify(crop,m3,q3);
  end
 end
end
end
function [H,pitch]=fitPlane(q,sz)
O=[sz(2)/2 sz(1)/2];sc=max(sz);n=size(q,3);u=zeros(size(q));p=zeros(n,1);
for i=1:n
 u(:,:,i)=(q(:,:,i)-O)/sc;v=q(:,:,i);a=v(2,:)-v(1,:);b=v(4,:)-v(1,:);p(i)=sqrt(abs(det([a;b])))/sc;
end
p0=max(.01,median(p));z0=[0,0,0,0,log(p0)];
opt=optimset('Display','off','MaxIter',900,'MaxFunEvals',1800,'TolX',1e-5);
z=fminsearch(@objective,z0,opt);H=projective(z);pitch=exp(z(5))*sc;
 function e=objective(z)
  if any(abs(z(1:4))>[1 1 1.25 1.25])||abs(z(5)-log(p0))>1.5,e=1e3+sum(z.^2);return,end
  h=projective(z);v=zeros(7*n,1);p=exp(z(5));
  for j=1:n
   a=map(u(:,:,j),h);q=circshift(a,-1,1)-a;x=(q(1,:)-q(3,:))/2;y=(q(2,:)-q(4,:))/2;
   v(7*j-6:7*j)=[(norm(x)-p)/p0;(norm(y)-p)/p0;dot(x,y)/p0^2;(q(1,:)+q(3,:))'/p0;(q(2,:)+q(4,:))'/p0];
  end
  e=sum(.055^2*(sqrt(1+(v/.055).^2)-1));
 end
end
function H=projective(z),H=[1 z(1) 0;0 exp(z(2)) 0;z(3) z(4) 1];end
function q=map(p,H),a=[p ones(size(p,1),1)]*H';q=a(:,1:2)./a(:,3);end
function [mask,origin]=component(cc,s,c)
 sz=cc.ImageSize;
 % Identify component by centroid proximity; do not require its center pixel to be material.
 if isempty(s),mask=[];origin=[];return,end
 cent=vertcat(s.Centroid)-1;[~,j]=min(vecnorm(cent-c,2,2));
 [y,x]=ind2sub(sz,cc.PixelIdxList{j});ys=max(1,min(y)-12):min(sz(1),max(y)+12);xs=max(1,min(x)-12):min(sz(2),max(x)+12);origin=[xs(1)-1 ys(1)-1];mask=false(numel(ys),numel(xs));mask(sub2ind(size(mask),y-origin(2),x-origin(1)))=true;
end
function [rgb,m,q]=globalFrame(a,mask,origin,c,original,H,pitch,O,sc)
 cp=map((c-O)/sc,H)*sc;scale=170/pitch;[X,Y]=meshgrid(0:339);p=([X(:) Y(:)]-170)/scale+cp;u=map(p/sc,inv(H))*sc+O;
 x=reshape(u(:,1),340,340);y=reshape(u(:,2),340,340);
 m=interp2(double(mask),x-origin(1)+1,y-origin(2)+1,'linear',0)>.5;
 rgb=zeros(340,340,3);for ch=1:3,rgb(:,:,ch)=interp2(a(:,:,ch),x+1,y+1,'linear',1);end
 b=jigsaw_auto.pixels.gaussian(double(m),2,'Padding','symmetric');[gx,gy]=gradient(b);mag=hypot(gx,gy);theta=angle(sum(mag(:).^3.*exp(4i*atan2(gy(:),gx(:)))))/4*180/pi;
 % Rotate with MATLAB native loose bounds and shoulder peak objective.
 ar=jigsaw_auto.pixels.rotate(rgb,theta,'bilinear','loose');mr=jigsaw_auto.pixels.rotate(m,theta,'nearest','loose');edge=mr&~jigsaw_auto.pixels.shrink(mr,jigsaw_auto.pixels.footprint('diamond',1));
 [xc,xp]=peakPair(sum(edge,1));[yc,yp]=peakPair(sum(edge,2)');xp=.7*xp+.3*170;yp=.7*yp+.3*170;
 q0=[xc-xp/2 yc-yp/2;xc+xp/2 yc-yp/2;xc+xp/2 yc+yp/2;xc-xp/2 yc+yp/2]-1;
 R=[cosd(theta) -sind(theta);sind(theta) cosd(theta)];pp=(q0-[(size(ar,2)-1)/2 (size(ar,1)-1)/2])*R'+169.5;
 plane=(pp-170)/scale+cp;q=map(plane/sc,inv(H))*sc+O;
 [~,k]=align(q,original);q0=circshift(q0,-k,1);q=circshift(q,-k,1);
 [rgb,m]=jigsaw_auto.geometry.PieceGeometry.rectify(ar,mr,q0);
end
function [c,p]=peakPair(h)
 h=jigsaw_auto.pixels.gaussian(double(h),1.5,'Padding','symmetric');ix=find(h(2:end-1)>=h(1:end-2)&h(2:end-1)>h(3:end))+1;[~,j]=sort(h(ix),'descend');ix=ix(j(1:min(20,end)));best=-inf;c=(numel(h)+1)/2;p=170;
 for x=ix,for y=ix,if y-x>145&&y-x<195,v=h(x)+h(y)-.5*abs(y-x-170);if v>best,best=v;c=(x+y)/2;p=y-x;end,end,end,end
end
function [a,m,origin]=expanded(im,mask,o,~,pitch)
 pad=round(.30*pitch);x0=max(0,o(1)-pad);y0=max(0,o(2)-pad);x1=min(size(im,2),o(1)+size(mask,2)+pad);y1=min(size(im,1),o(2)+size(mask,1)+pad);a=im(y0+1:y1,x0+1:x1,:);m=false(size(a,1),size(a,2));m(o(2)-y0+(1:size(mask,1)),o(1)-x0+(1:size(mask,2)))=mask;origin=[x0 y0];
end
function [bestMask,bestQ]=repair(a,m)
 p=sqrt(nnz(m));near=jigsaw_auto.pixels.distance(m)<.22*p;e=false(size(m));
 for k=1:3,e=e|jigsaw_auto.pixels.canny(jigsaw_auto.pixels.gaussian(a(:,:,k),.6),'Canny',[.055 .137]);end
 e=e&near;dist=jigsaw_auto.pixels.distance(e);cand=cell(1,4);cand{1}=m;count=1;
 for k=[2 4 7]
  v=jigsaw_auto.pixels.fill(jigsaw_auto.pixels.closeMask(m|e,jigsaw_auto.pixels.footprint('diamond',k)),'holes');cc=jigsaw_auto.pixels.components(v,4);counts=cellfun(@(x)nnz(m(x)),cc.PixelIdxList);[~,j]=max(counts);v=false(size(m));v(cc.PixelIdxList{j})=true;v=jigsaw_auto.pixels.openMask(v,jigsaw_auto.pixels.footprint('diamond',2));if nnz(v)<1.32*nnz(m),count=count+1;cand{count}=v;end
 end
 best=inf;bestMask=m;bestQ=[];
 for k=1:count
  v=cand{k};[q,~]=jigsaw_auto.geometry.PieceGeometry.core(v);if isempty(q),[q,~]=jigsaw_auto.geometry.PieceGeometry.houghquad(v);end;if isempty(q),continue,end
  b=v&~jigsaw_auto.pixels.shrink(v,jigsaw_auto.pixels.footprint('diamond',1));sc=jigsaw_auto.geometry.PieceGeometry.fit(v,q)+2*median(min(dist(b),12))/p-.06*(nnz(v)/nnz(m)-1);
  if sc<best,best=sc;bestMask=v;bestQ=q;end
 end
end
function [q,k]=align(q,reference)
 v=inf(1,4);for j=0:3,v(j+1)=mean(vecnorm(circshift(q,-j,1)-reference,2,2));end;[~,k]=min(v);k=k-1;q=circshift(q,-k,1);
end
