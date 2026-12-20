function [im,m,ds,stats]=topFaces(L,im,m,frames,ds,rep)
% Resolve thickness and cast-shadow bands after the discrete layout is fixed.
% Use observed RGB and edge-recovered silhouettes in two camera frames.
before=jigsaw_auto.matching.contactArea(m,L);n=numel(L);cand=cell(n,1);
coverage=zeros(size(L)*100+81);
for k=1:n
 [y,x]=ind2sub(size(L),k);s=L(k);i=ceil(s/4);r=mod(s-1,4);
 yy=(y-1)*100+(1:181);xx=(x-1)*100+(1:181);
 coverage(yy,xx)=coverage(yy,xx)+rot90(m{i},r);
 g=rep(i,1);src=ds(g);
 options=cell(1,12);count=0;
 if isfield(frames,'outline') && numel(frames(3).outline)>=i && ~isempty(frames(3).outline{i})
  o=frames(3).origin{i};mask=jigsaw_auto.pixels.fill(frames(3).outline{i},'holes');
  crop=src.image(o(2)+(1:size(mask,1)),o(1)+(1:size(mask,2)),:);
  for h=[3 2]
   q=frames(h).quad{i};
   [a,b]=jigsaw_auto.geometry.PieceGeometry.rectify(crop,mask,q-o);
   d=jigsaw_auto.pixels.distance(~b);gray=jigsaw_auto.pixels.luminance(a);[gx,gy]=gradient(gray);
   % Competing top-face boundaries range from the silhouette to a thin
   % inward contour. Reward visible colour transitions at the boundary.
   for thickness=[0 1 1.5 2 2.5 3]
    face=d>thickness;rim=jigsaw_auto.pixels.perimeter(face);
    if ~any(rim(:)),continue,end
    contrast=mean(min(.25,hypot(gx(rim),gy(rim))));
    count=count+1;options{count}=struct('mask',face,'rgb',a,'quad',q,'bonus',250*contrast);
   end
  end
 end
 cand{k}=options(1:count);
end
window=false(size(coverage));window(41:end-41,41:end-41)=true;
chosen=zeros(n,1);
for pass=1:3
 for k=1:n
  [y,x]=ind2sub(size(L),k);s=L(k);i=ceil(s/4);r=mod(s-1,4);
  yy=(y-1)*100+(1:181);xx=(x-1)*100+(1:181);
  others=coverage(yy,xx)-rot90(m{i},r);
  want=rot90(window(yy,xx)&others==0,-r);
  best=nnz(xor(m{i},want));choice=0;
  for h=1:numel(cand{k})
   opt=cand{k}{h};cost=nnz(xor(opt.mask,want))-opt.bonus;
   if cost<best,best=cost;choice=h;end
  end
  if choice==0,continue,end
  opt=cand{k}{choice};chosen(k)=choice;m{i}=opt.mask;im{i}=opt.rgb;
  coverage(yy,xx)=others+rot90(m{i},r);
  g=rep(i,1);j=rep(i,2);ds(g).quad(:,:,j)=opt.quad;
 end
end
% Reproject selected faces for the source overlay, keeping raw segmentation.
for g=1:numel(ds)
 ds(g).faceMask=false(size(ds(g).sourceMask));
 for i=find(rep(:,1)==g)'
  j=rep(i,2);q=ds(g).quad(:,:,j);
  tf=jigsaw_auto.pixels.projectiveMap([40 40;140 40;140 140;40 140],q,'projective');
  pad=ceil(.9*max(max(q)-min(q)));c=mean(q);
  xs=max(1,floor(c(1)-pad)):min(size(ds(g).faceMask,2),ceil(c(1)+pad));
  ys=max(1,floor(c(2)-pad)):min(size(ds(g).faceMask,1),ceil(c(2)+pad));
  [X,Y]=meshgrid(xs-1,ys-1);[u,v]=jigsaw_auto.pixels.inversePoints(tf,X,Y);
  mask=interp2(double(m{i}),u+1,v+1,'nearest',0)>.5;
  ds(g).faceMask(ys,xs)=ds(g).faceMask(ys,xs)|mask;
 end
end
stats=struct('before',before,'after',jigsaw_auto.matching.contactArea(m,L),'changed',nnz(chosen));
end
