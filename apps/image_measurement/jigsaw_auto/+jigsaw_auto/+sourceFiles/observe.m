function d=observe(path,old)
if nargin<2,old=[];end
a=loadrgb(path,1800);info=imfinfo(path);dims=[info(1).Height info(1).Width];
if isempty(old)
 b=loadrgb(path,700);b=border(b,10);scan=max(dims)>2200&&jigsaw_auto.assembly.qtl(mean(b,2),.25)>.98&&std(b(:),1)<.025;
else,scan=old.scan;if scan,d=old;return,end
end
d=struct('path',char(path),'scan',scan,'image',a,'im',{{}},'mask',{{}},'centers',zeros(0,2),'quad',[],'sourceMask',false(size(a,1),size(a,2)));
if scan
 try
  work=round(min(max(dims),max(1800,min(4500,2400*sqrt(max(dims)/min(dims))))));b=loadrgb(path,work);
  raw=segmentScan(b);
  for k=1:numel(raw)
   r=raw(k);[x,m,q]=normalize(r.rgb,r.mask);[x,m]=jigsaw_auto.geometry.PieceGeometry.rectify(x,m,q);
   d.im{end+1}=x;d.mask{end+1}=m;d.centers(end+1,:)=r.c*min(1,1800/max(dims))/(size(b,2)/dims(2));
  end
  if isempty(d.im),error('No scan components');end
  d.sourceMask=jigsaw_auto.pixels.resize(globalmask(raw,size(b)),size(a,[1 2]),'nearest');return
 catch
  d.scan=false;d.im={};d.mask={};d.centers=zeros(0,2);
 end
end
raw=segment(a);d.sourceMask=globalmask(raw,size(a));
if ~isempty(old)
 d=old;[Ms,~]=jigsaw_auto.geometry.PieceGeometry.plane(old.quad,old.centers,.02*ones(size(old.centers,1),1));
 for k=1:numel(raw)
  r=raw(k);[delta,j]=min(vecnorm(old.centers-r.c,2,2));if delta>10,continue,end
  q=old.quad(:,:,j)-r.origin;M=[];if ~isempty(Ms),M=Ms(:,:,j);end
  original=q;[qq,sc,before]=jigsaw_auto.geometry.PieceGeometry.optimize(r.mask,q,M);if sc<before-.025,q=qq;end
  [rq,~]=jigsaw_auto.geometry.PieceGeometry.core(r.mask);
  if ~isempty(rq)
   ds=inf;for z=0:3,ds=min(ds,mean(vecnorm(rq-circshift(original,z,1),2,2)));end
   if ds/sqrt(nnz(r.mask))>.10
    [alt,~,~]=jigsaw_auto.geometry.PieceGeometry.optimize(r.mask,rq,M);
    if jigsaw_auto.geometry.PieceGeometry.loss(r.mask,alt,M)<jigsaw_auto.geometry.PieceGeometry.loss(r.mask,q,M)-.015,q=alt;end
   end
  end
  [d.im{j},d.mask{j}]=jigsaw_auto.geometry.PieceGeometry.rectify(r.rgb,r.mask,q);d.quad(:,:,j)=q+r.origin;
 end
 return
end
count=numel(raw);qs=zeros(4,2,count);quality=zeros(1,count);cent=zeros(count,2);keep=false(1,count);
for k=1:numel(raw)
 r=raw(k);[q,~]=jigsaw_auto.geometry.PieceGeometry.core(r.mask);[h,~]=jigsaw_auto.geometry.PieceGeometry.houghquad(r.mask);
 if isempty(q)||(~isempty(h)&&jigsaw_auto.geometry.PieceGeometry.fit(r.mask,h)<jigsaw_auto.geometry.PieceGeometry.fit(r.mask,q)-.01),q=h;end
 if isempty(q),continue,end
 qs(:,:,k)=q;quality(k)=jigsaw_auto.geometry.PieceGeometry.fit(r.mask,q);cent(k,:)=r.c;keep(k)=true;
end
qs=qs(:,:,keep);quality=quality(keep);cent=cent(keep,:);keep=find(keep);
[Ms,e]=jigsaw_auto.geometry.PieceGeometry.plane(qs,cent,quality);
for j=1:numel(keep)
 r=raw(keep(j));q=qs(:,:,j);prior=quality(j);
 if ~isempty(Ms)&&(e(j)>.14||prior>.025)
  [p,~]=jigsaw_auto.geometry.PieceGeometry.constrain(r.mask,q,Ms(:,:,j));qc=jigsaw_auto.geometry.PieceGeometry.fit(r.mask,p);
  if (e(j)>.32&&qc<.16)||(qc<=prior+.012&&(e(j)>.20||qc<prior-.003)),q=p;end
 end
 [d.im{j},d.mask{j}]=jigsaw_auto.geometry.PieceGeometry.rectify(r.rgb,r.mask,q);d.centers(j,:)=r.c;d.quad(:,:,j)=q+r.origin;
end
if isempty(d.im),error('No separated puzzle pieces detected: %s',path);end
end
function a=loadrgb(path,w)
[a,map]=imread(path);if ~isempty(map),a=ind2rgb(a,map);end
a=labkit.image.im2double(a);if size(a,3)==1,a=repmat(a,1,1,3);end
a=a(:,:,1:3);if max(size(a,[1 2]))>w,a=jigsaw_auto.pixels.resize(a,w/max(size(a,[1 2])));end
end
function b=border(a,k)
k=min([k size(a,1) size(a,2)]);b=[reshape(a(1:k,:,:),[],3);reshape(a(end-k+1:end,:,:),[],3);reshape(a(:,1:k,:),[],3);reshape(a(:,end-k+1:end,:),[],3)];
end
function raw=segmentScan(a)
b=median(border(a,max(2,round(.025*min(size(a,[1 2]))))),1);th=max(.35,min(.94,min(b)-.17));sat=max(.10,min(.28,max(b)-min(b)+.10));m=min(a,[],3)<th|(max(a,[],3)-min(a,[],3))>sat;
m=jigsaw_auto.pixels.fill(closepad(m,2,4),'holes');[lab,c]=labels(m);ids=find(c>numel(m)*.0006&c<numel(m)*.45);
v=sort(c(ids));if isempty(v),error('No scan components');end
rep=v(find(cumsum(v)>=sum(v)/2,1));ids=ids(c(ids)>=.42*rep&c(ids)<=2.05*rep);raw=crops(a,lab,ids,[],[],false);
end
function raw=segment(a)
b=median(border(a,30),1);wood=max(b)-min(b)>.10;
raw=segmentPass(a,wood,false);
if ~wood,return,end
sec=segmentPass(a,wood,true);if numel(raw)<3,raw=sec;return,end
rep=median(arrayfun(@(r)nnz(r.mask),raw));pitch=sqrt(rep);
count=numel(raw);raw=[raw repmat(raw(1),1,numel(sec))];
for k=1:numel(sec)
 r=sec(k);ar=nnz(r.mask);if ar<=.48*rep||ar>=1.8*rep,continue,end
 c=vertcat(raw(1:count).c);nearby=find(vecnorm(c-r.c,2,2)<.87*pitch);
 if isempty(nearby),count=count+1;raw(count)=r;elseif isscalar(nearby)
  old=nnz(raw(nearby).mask);if old<.76*rep&&ar>.74*rep&&ar<1.42*rep&&ar>1.2*old,raw(nearby)=r;end
 end
end
raw=raw(1:count);
end
function raw=segmentPass(a,wood,relaxed)
g=mean(a,3);sat=max(a,[],3)-min(a,[],3);small=alignResize(g,max(2,round(size(g)*.25)));tmp=jigsaw_auto.pixels.surround(small,[40 40],'symmetric');tmp=jigsaw_auto.pixels.closeMask(tmp,jigsaw_auto.pixels.footprint('square',41));tmp=tmp(41:end-40,41:end-40);bg=alignResize(gauss(tmp,4),size(g));
if wood
 sm=alignResize(a,max(2,round(size(g)*.125)));back=sm;
 for c=1:3,back(:,:,c)=gauss(jigsaw_auto.pixels.middle(sm(:,:,c),[31 31],'symmetric'),3);end
 back=alignResize(back,size(g));dc=sqrt(sum((a./(sum(a,3)+.05)-back./(sum(back,3)+.05)).^2,3));dl=sqrt(sum((a-back).^2,3));
 if relaxed,m=dc>.022|dl>.095;strong=dc>.034|dl>.14;else,m=dc>.045|dl>.18;strong=dc>.06|dl>.25;end
else,m=bg-g>.08|sat>.12;strong=bg-g>.16|sat>.12;
end
strong=jigsaw_auto.pixels.fill(jigsaw_auto.pixels.closeMask(jigsaw_auto.pixels.openMask(strong,jigsaw_auto.pixels.footprint('diamond',2)),jigsaw_auto.pixels.footprint('diamond',5)),'holes');[gx,gy]=gradient(g);grad=hypot(gx,gy);white=jigsaw_auto.assembly.qtl(g(:),.9)>.95;
if white
 % On shaded paper, a global cutoff merges pieces into the dark background.
 % Retain the original bright-paper decision in evenly lit areas.
 if nnz(bg<.90)>.02*numel(g)
  m=g<min(.78,.74*bg)|sat>.12;
 else
  m=min(a,[],3)<.82|sat>.11;
 end
end
m=jigsaw_auto.pixels.fill(closepad(jigsaw_auto.pixels.openMask(m,jigsaw_auto.pixels.footprint('diamond',2)),5,6),'holes');[lab,c]=labels(m);ids=find(c>numel(g)*.0013&c<numel(g)*.12);
if ~wood && numel(ids)>3
    [lab,ids,c]=splitShadows(lab,ids,c,g,bg,sat);
end
if relaxed&&numel(ids)>3
 rep=median(c(ids));pitch=sqrt(rep);new=zeros(1,8*numel(ids));out=0;last=numel(c);c=[c zeros(1,8*numel(ids))];
 for i=ids(:)'
  if c(i)<1.52*rep,out=out+1;new(out)=i;continue,end
  [y,x]=find(lab==i);ys=min(y):max(y);xs=min(x):max(x);reg=lab(ys,xs);mm=reg==i;temp=jigsaw_auto.pixels.distance(~mm);[X,Y]=meshgrid(1:numel(xs),1:numel(ys));peaks=zeros(8,2);found=0;
  for j=1:min(8,round(c(i)/rep))
   [v,z]=max(temp(:));if v<.22*pitch,break,end
   [yy,xx]=ind2sub(size(temp),z);found=found+1;peaks(found,:)=[xx yy];temp((X-xx).^2+(Y-yy).^2<(.7*pitch)^2)=0;
  end
  peaks=peaks(1:found,:);
  if size(peaks,1)<2,out=out+1;new(out)=i;continue,end
  dd=zeros([size(mm),size(peaks,1)]);for j=1:size(peaks,1),dd(:,:,j)=(X-peaks(j,1)).^2+(Y-peaks(j,2)).^2;end
  [~,near]=min(dd,[],3);ok=true;for j=1:size(peaks,1),if nnz(mm&near==j)<.48*rep,ok=false;end,end
  if ~ok,out=out+1;new(out)=i;continue,end
  for j=1:size(peaks,1),last=last+1;c(last)=nnz(mm&near==j);reg(mm&near==j)=last;out=out+1;new(out)=last;end;lab(ys,xs)=reg;
 end
 ids=new(1:out);
end
if white && ~isempty(ids)
    rep=median(c(ids));
    ids=ids(c(ids)>.42*rep & c(ids)<2.05*rep);
end
raw=crops(a,lab,ids,strong,grad,~white);
end
function [lab,ids,areas]=splitShadows(lab,ids,areas,gray,background,saturation)
% Neighboring tabs may be joined by a broad shadow on a light substrate.
% Normalize to the local field. Keep the original region unless at least
% two substantial cores explain most of the observed area.
typical=median(areas(ids));
large=ids(areas(ids)>1.15*typical);
minimumCore=.35*typical;
next=numel(areas);
capacity=next+floor(sum(areas(large))/minimumCore);
areas=[areas zeros(1,capacity-next)];
active=false(1,capacity);
active(ids)=true;
for id=large(:)'
    [y,x]=find(lab==id);
    rows=min(y):max(y);
    cols=min(x):max(x);
    region=lab(rows,cols);
    % A one-quarter drop in brightness or a strong chromatic difference
    % separates printed faces from weak, nearly neutral cast shadows.
    dark=gray(rows,cols)<.74*background(rows,cols);
    core=(region==id) & (dark | saturation(rows,cols)>.16);
    core=jigsaw_auto.pixels.openMask(core,ones(3));
    core=jigsaw_auto.pixels.fill(jigsaw_auto.pixels.closeMask(core,ones(3)),'holes');
    bodies=jigsaw_auto.pixels.components(core & region==id,4);
    sizes=cellfun(@numel,bodies.PixelIdxList);
    % Permit foreshortening at the far end of an oblique scene.
    keep=find(sizes>minimumCore);
    if numel(keep)<2 || sum(sizes(keep))<.75*areas(id)
        continue
    end
    % Adjacent equal-pitch faces share local magnification. A factor
    % of two in area already allows a 41 percent linear difference.
    if max(sizes(keep))>2*min(sizes(keep))
        continue
    end
    region(region==id)=0;
    active(id)=false;
    for j=keep(:)'
        next=next+1;
        region(bodies.PixelIdxList{j})=next;
        areas(next)=sizes(j);
        active(next)=true;
    end
    lab(rows,cols)=region;
end
ids=find(active);
areas=areas(1:next);
end
function m=closepad(m,n,p)
a=jigsaw_auto.pixels.surround(m,[p p],false);a=jigsaw_auto.pixels.closeMask(a,jigsaw_auto.pixels.footprint('diamond',n));m=a(p+1:end-p,p+1:end-p);
end
function [l,c]=labels(m)
cc=jigsaw_auto.pixels.components(m,4);keys=cellfun(@(v)min(mod(v-1,size(m,1))*size(m,2)+floor((v-1)/size(m,1))),cc.PixelIdxList);[~,ord]=sort(keys);l=zeros(size(m));c=zeros(1,numel(ord));
for k=1:numel(ord),v=cc.PixelIdxList{ord(k)};l(v)=k;c(k)=numel(v);end
end
function raw=crops(a,lab,ids,strong,grad,refine)
raw=repmat(struct('rgb',[],'mask',[],'c',[],'origin',[]),1,numel(ids));count=0;
for i=ids(:)'
 [y,x]=find(lab==i);ys=max(1,min(y)-12):min(size(lab,1),max(y)+12);xs=max(1,min(x)-12):min(size(lab,2),max(x)+12);m=lab(ys,xs)==i;
 if refine
  cand=strong(ys,xs)&m;[l,c]=labels(cand);
  if ~isempty(c),[~,j]=max(c);b=l==j;edge=m&~jigsaw_auto.pixels.shrink(m,jigsaw_auto.pixels.footprint('diamond',1));be=b&~jigsaw_auto.pixels.shrink(b,jigsaw_auto.pixels.footprint('diamond',1));g=grad(ys,xs);
   if nnz(b)>=.80*nnz(m)&&nnz(b)>=.95*nnz(cand)&&median(g(be))>=median(g(edge)),m=b;end
  end
 end
 [y,x]=find(m);origin=[xs(1)-1 ys(1)-1];count=count+1;raw(count)=struct('rgb',a(ys,xs,:),'mask',m,'c',[mean(x)-1 mean(y)-1]+origin,'origin',origin);
end
end
function m=globalmask(raw,sz)
m=false(sz(1),sz(2));
for k=1:numel(raw),r=raw(k);x=r.origin(1)+(1:size(r.mask,2));y=r.origin(2)+(1:size(r.mask,1));m(y,x)=m(y,x)|r.mask;end
end
function [a,m,q]=normalize(a,m)
b=gauss(double(m),2);
[gx,gy]=gradient(b);
mag=hypot(gx,gy);
phasor=exp(4i*atan2(gy(:),gx(:)));
theta=angle(sum(mag(:).^3.*phasor))/4*180/pi;
[a,m]=rotateLoose(a,m,theta);
edge=m&~jigsaw_auto.pixels.shrink(m,jigsaw_auto.pixels.footprint('diamond',1));p=sqrt(nnz(m));x=pair(sum(edge,1),p);y=pair(sum(edge,2)',p);
if isempty(x)||isempty(y),error('Shoulder peaks not found');end
q=[x(1) y(1);x(2) y(1);x(2) y(2);x(1) y(2)]-1;
end
function b=pair(h,p)
x=-6:6;w=exp(-x.^2/(2*1.5^2));w=w/sum(w);h=conv(jigsaw_auto.pixels.surround(double(h),[0 6],'symmetric'),w,'valid');ix=find(h(2:end-1)>=h(1:end-2)&h(2:end-1)>h(3:end))+1;[~,j]=sort(h(ix),'descend');ix=ix(j(1:min(15,end)));best=-inf;b=[];
for i=ix,for j=ix,if j-i>.65*p&&j-i<1.35*p,v=(h(i)+h(j))*exp(-2*((j-i)/p-1)^2);if v>best,best=v;b=[i j];end,end,end,end
end

function a=alignResize(a,sz)
% Endpoint-aligned linear interpolation, equivalent to ndimage.zoom grid_mode=false.
[x,y]=meshgrid(linspace(1,size(a,2),sz(2)),linspace(1,size(a,1),sz(1)));
b=zeros(sz(1),sz(2),size(a,3));for k=1:size(a,3),b(:,:,k)=interp2(a(:,:,k),x,y,'linear');end;a=b;
end
function a=gauss(a,s)
a=jigsaw_auto.pixels.gaussian(a,s,'Padding','symmetric','FilterSize',2*round(4*s)+1);
end
function [b,n]=rotateLoose(a,m,theta)
% Same output bounds and inverse pixel-center coordinates as reference.
c=cosd(theta);s=sind(theta);A=[c s;-s c];sz=size(m);bounds=A*[0 0 sz(1) sz(1);0 sz(2) 0 sz(2)];
o=floor(max(bounds,[],2)-min(bounds,[],2)+.5);[X,Y]=meshgrid(0:o(2)-1,0:o(1)-1);
dy=Y-(o(1)-1)/2;dx=X-(o(2)-1)/2;yy=c*dy+s*dx+(sz(1)-1)/2+1;xx=-s*dy+c*dx+(sz(2)-1)/2+1;
b=zeros(o(1),o(2),3);for k=1:3,b(:,:,k)=interp2(a(:,:,k),xx,yy,'linear',1);end;n=interp2(double(m),xx,yy,'nearest',0)>.5;
end
