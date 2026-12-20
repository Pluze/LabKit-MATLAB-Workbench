function R=largeSheet(path,progress,advance,live,reference,cap,policy,audit,components)
if nargin<8,audit=false;end
if nargin<6,cap=[];end
if nargin<7,policy='auto';end
if nargin<5,reference=[];end
deep=strcmpi(policy,'deep');if deep,policy='auto';end
compare=strcmpi(policy,'multiscale');if compare,policy='auto';end
if nargin<4,live=[];end
% A single sheet of separated, equal-scale pieces on a uniform background.
R=[];I=jigsaw_auto.pixels.bytes(imread(path));if min(size(I,[1 2]))<3||size(I,3)~=3,return,end
bg=bgColor(I);
table=min(size(I,[1 2]))>=128 && min(bg)<190 && (max(bg)-min(bg)>6 || std(single(jigsaw_auto.pixels.luminance(I(1,:,:))))>25);
% A light paper background with a visible brightness gradient also needs
% local substrate modelling. Keep uniform scans on the scan path.
border=single(I([1:3 end-2:end],:,:));
paper=min(bg)>=190 && min(size(I,[1 2]))>=512 && std(border(:,:,2),0,'all')>6;
table=table || paper;
minimum=80;
if deep && table && isempty(reference)
 R=jigsaw_auto.assembly.explore(path,I,progress,advance,live);return
end
trial=nargin>=9 && isstruct(components);
provided=nargin>=9 && iscell(components) && ~isempty(components);
if trial,table=true;end
if provided
 table=true;bw=false(size(I,[1 2]));
 for z=1:numel(components),bw(components{z})=true;end
 varying=true;level=24;noise=0;minimum=8;
elseif table
 if trial,bw=components.mask;else,bw=jigsaw_auto.sourceFiles.tableMask(I);end
 varying=true;level=24;noise=0;minimum=8;
else
b=single([I(1:3,:,:);I(end-2:end,:,:)]);
b=reshape(b,[],3);bg=median(b,1);noise=median(max(abs(b-bg),[],2));
% Fit slowly varying illumination on a reduced image when the border varies.
probe=jigsaw_auto.pixels.resize(jigsaw_auto.pixels.luminance(I),[96 96],'bilinear');
blocks=reshape(permute(reshape(probe,12,8,12,8),[1 3 2 4]),144,[]);
levels=median(single(blocks));
varying=noise>5 || (max(levels)-min(levels)>20 && nnz(levels>mean(bg)+12)>=6);
if varying
 sample=jigsaw_auto.pixels.resize(I,256/max(size(I,[1 2])),'nearest');
 field=jigsaw_auto.pixels.middle(jigsaw_auto.pixels.luminance(sample),[31 31],'symmetric');
 if min(field(:))<40,varying=false;end
end
if varying
 gain=median(single(field(:)))./jigsaw_auto.pixels.resize(single(field),size(I,[1 2]),'bilinear');
 for c=1:3
  I(:,:,c)=uint8(single(I(:,:,c)).*gain);
 end
 b=reshape(single([I(1:3,:,:);I(end-2:end,:,:)]),[],3);
 bg=median(b,1);noise=median(max(abs(b-bg),[],2));
 if noise>14,return,end
end
delta=zeros(size(I,[1 2]),'single');
for c=1:3,delta=max(delta,abs(single(I(:,:,c))-bg(c)));end
level=max(24,6*noise);
% A clean mid-tone background can hide pale or low-contrast artwork.
if min(bg)>80 && (max(bg)<=180 || varying) && noise<5
 level=max(10,5*noise);
end
contrast=.5*jigsaw_auto.pixels.expand(delta,ones(3));bw=delta>max(level,contrast);
% A cast shadow is usually a weak, nearly achromatic change from a
% bright substrate. Estimate the foreground contrast from strong pixels.
if min(bg)>180 && ~varying
 probe=delta(1:6:end,1:6:end);strong=probe(probe>max(2*level,64));
 if ~isempty(strong)
  % Broad penumbrae persist away from sharp anti-aliased boundaries.
  band=bw & delta<.4*median(strong);
  if nnz(jigsaw_auto.pixels.openMask(band,ones(3)))>.01*nnz(bw)
   bw=bw & ~band;
  end
 end
end
% In consistently coloured scenes use chroma to reject grey shadows.
if max(bg)-min(bg)<8 && min(bg)>80 && min(bg)<230
 sample=I(1:5:end,1:5:end,:);
 chroma=single(max(sample,[],3)-min(sample,[],3));
 values=chroma(bw(1:5:end,1:5:end));
 if ~isempty(values) && median(values)>16 && std(values)<.45*mean(values) && mean(values>.35*median(values))>.88
  bw=single(max(I,[],3)-min(I,[],3))>.45*median(values);
 end
end
if level<24
 bw=jigsaw_auto.pixels.closeMask(bw,ones(3));
end
bw=jigsaw_auto.assembly.fillSheet(bw);
if min(bg)>180 && ~varying
 % Estimate a common dark sidewall only when the perimeter contains
 % a narrow luminance band largely absent from piece interiors.
 gray=jigsaw_auto.pixels.luminance(I);rim=jigsaw_auto.pixels.perimeter(bw);inside=jigsaw_auto.pixels.shrink(bw,ones(9));
 if nnz(rim)>500 && nnz(inside)>500
  h=jigsaw_auto.pixels.histogram256(gray(rim))/nnz(rim);base=jigsaw_auto.pixels.histogram256(gray(inside))/nnz(inside);
  [peak,k]=max(movsum(h-base,9));
  if peak>.16 && k-1<median(gray(inside))-16
   wall=abs(single(gray)-(k-1))<=6 & bw & ~inside;
   if nnz(wall)<.22*nnz(bw),bw=jigsaw_auto.assembly.fillSheet(bw & ~wall);end
  end
 end
end
end
if provided
 cc.PixelIdxList=components(:)';cc.NumObjects=numel(components);
else
 cc=jigsaw_auto.pixels.components(bw);
end
areas=cellfun(@numel,cc.PixelIdxList);
initialAreas=areas(areas>=256);
keep=find(areas>=256);
canCompare=table && ~trial && ~provided && isempty(reference) && strcmp(policy,'auto');
if numel(keep)<minimum && (~table || numel(keep)<5)
 if canCompare,R=jigsaw_auto.assembly.explore(path,I,progress,advance,live);end
 return
end
area=median(areas(keep));
plane=[];
if trial && paper
 keep=keep(areas(keep)>.18*area);
 area=median(areas(keep));
end
if trial
 [local,plane] = projectedAreas(cc,keep,areas,size(bw));
end
% An oversized region may contain an assembled group. Split it before
% estimating the camera plane from individual tile areas.
if provided || (~isempty(plane) && all(areas(keep)<=1.68*local'))
 island=zeros(size(areas));
elseif table
 plane=[];
 [cc,areas,island]=splitGroups(cc,areas,area,size(bw));
 if trial && any(island)
  keep=find(areas>=256);
  [local,plane]=projectedAreas(cc,keep,areas,size(bw));
 end
end
if isempty(plane)
 keep=find(areas>.54*area & areas<(1.48+.2*table)*area);
else
 keep=keep(areas(keep)>.54*local' & areas(keep)<1.68*local');
end
% Perspective can enlarge a valid isolated piece beyond the global cap.
% Check rejected components against nearby accepted pieces only.
oversized=find(areas>=1.48*area & areas<2*area);
if varying && level<24 && numel(keep)>=32 && ~isempty(oversized)
 accepted=false(size(areas));pool=keep;coords=componentCenters(cc,pool,size(bw));
 for k=oversized
  [y,x]=ind2sub(size(bw),cc.PixelIdxList{k});
  [~,o]=mink(sum((coords-[mean(y) mean(x)]).^2,2),32);
  localArea=median(areas(pool(o)));
  if areas(k)<1.48*localArea && max(max(y)-min(y),max(x)-min(x))<=1.9*sqrt(localArea)
   accepted(k)=true;
  end
 end
 keep=[keep find(accepted)];
end
% Recover faint components without widening already reliable boundaries.
if level<24 && 5*noise<level && any(areas>.08*area & areas<=.54*area)
 faint=jigsaw_auto.assembly.fillSheet(jigsaw_auto.pixels.closeMask(delta>max(max(3+3*varying,(3+2*varying)*noise),contrast),ones(3)));
 known=false(size(bw));
 for k=keep,known(cc.PixelIdxList{k})=true;end
 extra=jigsaw_auto.pixels.components(faint);
 accepted=false(1,extra.NumObjects);
 for k=1:extra.NumObjects
  pixels=extra.PixelIdxList{k};
  if numel(pixels)>.40*area && numel(pixels)<1.48*area && ~any(known(pixels))
   accepted(k)=true;
   bw(pixels)=true;
  end
 end
 [cc,areas,keep]=includeComponents(cc,areas,keep,extra.PixelIdxList(accepted));
end
% Rejoin isolated fragments only outside the immediate footprint of
% accepted pieces. Keep the original segmentation for all good components.
if ~isempty(keep) && any(areas>.15*area & areas<=.54*area)
 known=false(size(bw));for k=keep,known(cc.PixelIdxList{k})=true;end
 radius=max(1,round(.10*sqrt(area)));
 isolated=bw;
 if varying && max(bg)-min(bg)<8
  % Channel range removes a common intensity offset on neutral substrates.
  % Keep faint color only near an observed fragment outside accepted pieces.
  rangeImage=max(I,[],3)-min(I,[],3);
  cutoff=max(5,max(bg)-min(bg)+3*noise);
  isolated=isolated | (rangeImage>cutoff & jigsaw_auto.pixels.expand(bw,ones(2*radius+1)));
 end
 isolated=isolated & ~jigsaw_auto.pixels.expand(known,ones(2*radius+1));
 blobs=jigsaw_auto.pixels.components(jigsaw_auto.assembly.fillSheet(jigsaw_auto.pixels.closeMask(isolated,ones(2*radius+1))));
 accepted=false(1,blobs.NumObjects);
 for k=1:blobs.NumObjects
  pixels=blobs.PixelIdxList{k};
  if numel(pixels)<.4*area || numel(pixels)>1.48*area || any(known(pixels)),continue,end
  [r,c]=ind2sub(size(bw),pixels);
  if max(max(r)-min(r),max(c)-min(c))>1.9*sqrt(area),continue,end
  accepted(k)=true;bw(pixels)=true;known(pixels)=true;
 end
 [cc,areas,keep]=includeComponents(cc,areas,keep,blobs.PixelIdxList(accepted));
 if varying && level<24
  % Expand isolated fragments without duplicating accepted pieces.
  % Nearby direct fragments must also pass the joint footprint test.
  w=ceil(sqrt(area));centers=[componentCenters(cc,keep,size(bw));nan(blobs.NumObjects,2)];
  for k=1:blobs.NumObjects
   pix=blobs.PixelIdxList{k};pix=pix(bw(pix));
   if numel(pix)<=.05*area || numel(pix)>.54*area || any(known(pix)),continue,end
   [y,x]=ind2sub(size(bw),pix);
   near=any(sum((centers-[mean(y) mean(x)]).^2,2)<area);
   if near && numel(pix)<=.15*area,continue,end
   r=max(1,round(mean(y))-w):min(size(bw,1),round(mean(y))+w);
   c=max(1,round(mean(x))-w):min(size(bw,2),round(mean(x))+w);
   rr=max(1,r(1)-radius):min(size(bw,1),r(end)+radius);
   cols=max(1,c(1)-radius):min(size(bw,2),c(end)+radius);
   blocked=jigsaw_auto.pixels.expand(known(rr,cols),ones(2*radius+1));
   allowed=~blocked(r-rr(1)+1,c-cols(1)+1);
   patch=delta(r,c);previous=numel(keep);minimum=.54;
   % Prefer direct evidence, then suppress noise and bridge small gaps.
   for pass=1:3
    if near && pass>1,break,end
    if pass==2
     patch=conv2(patch,ones(3)/9,'same');minimum=.40;
    end
    mask=patch>max(4,4*noise) & allowed;
    if pass==3
     if radius<=1,break,end
     mask=jigsaw_auto.pixels.closeMask(mask,ones(2*radius+1));
    end
    f=jigsaw_auto.pixels.fill(jigsaw_auto.pixels.closeMask(mask,ones(3)),'holes');
    local=jigsaw_auto.pixels.components(f);
    for j=1:local.NumObjects
     q=local.PixelIdxList{j};
     if numel(q)<minimum*area || numel(q)>1.48*area,continue,end
     [iy,ix]=ind2sub(size(f),q);
     if max(max(iy)-min(iy),max(ix)-min(ix))>1.9*sqrt(area),continue,end
     pixels=reshape(sub2ind(size(bw),r(iy),c(ix)),[],1);
     if any(known(pixels)) || nnz(ismember(pix,pixels))<.8*numel(pix),continue,end
     mid=[mean(r(iy)) mean(c(ix))];
     neighbors=find(sum((centers-mid).^2,2)<area);
     if ~isempty(neighbors)
      % Preserve direct fragments eligible for the joint footprint test.
      if pass>1 || numel(neighbors)>1 || numel(q)>=area,continue,end
      other=keep(neighbors);
      if areas(other)>=area || areas(other)+numel(q)>1.48*area,continue,end
      if ~fitsPiece([cc.PixelIdxList{other};pixels],size(bw),area),continue,end
     elseif near
      continue
     end
     centers(numel(keep)+1,:)=mid;
     [cc,areas,keep]=includeComponents(cc,areas,keep,{pixels});
     bw(pixels)=true;known(pixels)=true;
     break
    end
    if numel(keep)>previous,break,end
   end
  end
 end
end
% Two accepted fragments can belong to one faint piece. Check their
% separation and joint footprint before computing rectification scales.
if varying && ~isempty(keep)
 small=keep(areas(keep)<area);
 taken=false(size(areas));cent=componentCenters(cc,small,size(bw));
 [~,ord]=sort(cent(:,1));cent=cent(ord,:);small=small(ord);
 for j=1:numel(small)
  a=small(j);if taken(a),continue,end
  for k=j+1:numel(small)
   if cent(k,1)-cent(j,1)>sqrt(area),break,end
   b=small(k);
   if taken(b)||areas(a)+areas(b)>1.48*area||sum((cent(j,:)-cent(k,:)).^2)>area,continue,end
   pixels=[cc.PixelIdxList{a};cc.PixelIdxList{b}];
   if ~fitsPiece(pixels,size(bw),area),continue,end
   cc.PixelIdxList{a}=pixels;areas(a)=numel(pixels);taken(b)=true;break
  end
 end
 keep=keep(~taken(keep));
end
n=numel(keep);
incomplete=n<minimum || sum(areas(keep))<.85*nnz(bw);
% A rejected foreground must not prevent the other substrate models from
% competing. Large counts with only elongated factors can signal lost tiles.
if canCompare && (incomplete || n<=80 || (n<=256 && ~jigsaw_auto.assembly.compactGrid(n)))
 R=jigsaw_auto.assembly.explore(path,I,progress,advance,live);
 if ~isempty(R) || incomplete,return,end
end
if incomplete,return,end
if ~isempty(live),live('Detected foreground',bw);end
progress(sprintf('Rectifying %d separated pieces',n));advance(.12);
pitch=sqrt(mean(areas(keep)));if abs(pitch-round(pitch))<.15,pitch=round(pitch);end
if isempty(cap),cap=max(48,min(80,4*floor(sqrt(8e6/n)/4)));end
validateattributes(cap,{'numeric'},{'scalar','integer','>=',16});
p=max(16,min(4*floor(cap/4),4*round(pitch/4)));
scale=ones(n,1);
if varying
 xy=zeros(n,2);
 for t=1:n
  [rr,ccol]=ind2sub(size(bw),cc.PixelIdxList{keep(t)});xy(t,:)=[mean(ccol) mean(rr)];
 end
 xy=xy./size(bw,[2 1])-.5;
 Z=[ones(n,1) xy sum(xy.^2,2)];
 target=sqrt(areas(keep(:))')/pitch;
 good=true(n,1);
 for pass=1:3
  scale=Z*(Z(good,:)\target(good));
  good=abs(scale-target)<.15;
 end
 scale=max(.75,min(1.25,scale));
 if ~isempty(plane)
  camera=xy.*size(bw,[2 1])/max(size(bw));
  depth=1+camera*plane;
  scale=depth.^1.5;
  scale=scale/sqrt(mean(scale.^2));
 end
end
alpha=[];
if ~table && n>=2048 && isempty(reference) && strcmp(policy,'auto')
 alpha=jigsaw_auto.sourceFiles.edgeCoverage(I,bg,level);
end
pitches=p;
% Use a second lattice only if a full octave fits the sampling budget.
% Explicit multiscale mode can also use a fractional octave.
adaptive=~compare && strcmpi(policy,'auto') && 2*p<=cap;
if (compare || adaptive) && isempty(reference) && n>=2048 && p<4*floor(cap/4)
 pitches=[p min(2*p,4*floor(cap/4))];
end
% Estimate geometry once. Only the sampling lattice changes on the second pass.
transforms=zeros(2,2,n);
feedback=trial && n<=1200 && n>=8;
if feedback,pitches=[p p];adaptive=false;end
% Cache only tight source crops, never full rectified images.
if numel(pitches)>1,crops=cell(n,2);origins=zeros(n,2);end
centers=zeros(n,3);
for pass=1:numel(pitches)
 p=pitches(pass);
 if pass>1
  if adaptive && (~isstruct(best.review) || best.review.conflicts==0 || ...
      best.support>=2*n-sum(size(best.layout)))
   break
  end
  if feedback
   if ~isfinite(best.residual),break,end
   field=jigsaw_auto.geometry.planeFit(centers,transforms,scale,err);
   progress('Refitting disputed edges against the common plane');
  else
   progress('Rechecking disputed seams at higher resolution');
  end
 end
 if ~isempty(live),measured=zeros(2,2,n);end
 images=cell(n,1);masks=images;
 [X,Y]=meshgrid(((1:2*p)-p-.5)*pitch/p);
 soft=zeros(4*n,p);
 for j=1:n
  if pass==1
   [y,x]=ind2sub(size(bw),cc.PixelIdxList{keep(j)});
   x0=min(x)-1;y0=min(y)-1;
   m=false(max(y)-y0,max(x)-x0);m(sub2ind(size(m),y-y0,x-x0))=true;
   if numel(pitches)>1,crops{j,1}=m;origins(j,:)=[x0 y0];end
   % Four-connected boundary, treating pixels outside the crop as background.
   rim=m;
   rim(2:end-1,2:end-1)=m(2:end-1,2:end-1) & ...
    ~(m(1:end-2,2:end-1) & m(3:end,2:end-1) & m(2:end-1,1:end-2) & m(2:end-1,3:end));
   [v,u]=find(rim);u=u+x0;v=v+y0;
   % Vote for two parallel shoulders a pitch apart on each axis.
   basis=eye(2);
   if ~isempty(plane)
    % A normal lens approximates one frame width in focal pixels. Undo
    % the local anisotropy before shoulder voting, preserving area.
    basis=(eye(2)+camera(j,:)'*plane')/(eye(2)+plane*plane')^.5;
    basis=basis/sqrt(det(basis));
    anchor=[mean(x) mean(y)];
    uv=([u v]-anchor)/basis';
    u=uv(:,1);v=uv(:,2);
   end
   [cx,cy,a]=shoulders(u,v,pitch*scale(j));
   if table && isempty(plane) && hypot(cx-median(x),cy-median(y))>.23*pitch
    % Keep detached fibres from attracting the shoulder vote.
    core=jigsaw_auto.pixels.distance(~jigsaw_auto.pixels.surround(m,[1 1]));core=core(2:end-1,2:end-1);
    [rr,ss]=find(core>.75*max(core(:)));
    cx=median(ss)+x0;cy=median(rr)+y0;
   end
   if abs(a)<.015 && ~varying
    a=0;cx=round(cx-.5)+.5;cy=round(cy-.5)+.5;
   end
   T=[cos(a) -sin(a);sin(a) cos(a)];
   if varying
    % Fit the four straight shoulders while excluding tabs and corners.
    uv=[u-cx v-cy]*T;span=pitch*scale(j);
    bx=shoulderFit(uv(:,1),uv(:,2),span);
    by=shoulderFit(uv(:,2),uv(:,1),span);
    M=[1 -bx(3);-by(3) 1];
    T=T/M;
    offset=T*[bx(1);by(1)];cx=cx+offset(1);cy=cy+offset(2);
    T=T*diag(1+2*[bx(2) by(2)]/span);
    a=atan2(T(2,1),T(1,1));
   end
   if ~isempty(plane)
    center=anchor+[cx cy]*basis';
    cx=center(1);cy=center(2);T=basis*T;
    a=atan2(T(2,1),T(1,1));
   end
   transforms(:,:,j)=T;centers(j,:)=[cx cy a];
  else
   m=crops{j,1};x0=origins(j,1);y0=origins(j,2);
   T=transforms(:,:,j);cx=centers(j,1);cy=centers(j,2);a=centers(j,3);
  end
  if feedback && pass>1
   weight=min(1,err(j)/max(.01,median(err)));
   T=T+weight*(field(:,:,j)-T);
   centers(j,3)=atan2(T(2,1),T(1,1));
  end
  if ~isempty(live),measured(:,:,j)=T*(scale(j)*pitch/p);end
  xx=cx+scale(j)*(X*T(1,1)+Y*T(1,2));yy=cy+scale(j)*(X*T(2,1)+Y*T(2,2));
  if isempty(reference) && (a~=0 || varying)
   if pass>1
    face=crops{j,2};
    if feedback && err(j)>=median(err)
     patch=I(y0+(1:size(m,1)),x0+(1:size(m,2)),:);
     face=jigsaw_auto.geometry.refineFace(patch,m);
    end
   else
   face=m;
   if ~isempty(alpha)
    % Preserve the segmented interior and holes. Adjust only the boundary band.
    face=double(m);
    count=conv2(face,ones(3),'same');
    boundary=count>0 & count<9;
    values=alpha(y0+(1:size(m,1)),x0+(1:size(m,2)));
    face(boundary)=double(values(boundary))/255;
   end
   if numel(pitches)>1,crops{j,2}=face;end
   end
   soft(4*j-3:4*j,:)=jigsaw_auto.geometry.softContour(face,xx-x0,yy-y0,pass>1);
  else
   soft(4*j-3:4*j,:)=NaN;
  end
  if feedback && pass>1
   cover=interp2(double(face),xx-x0,yy-y0,'linear',0);
   mask=cover>=.5;rgb=uint8(255*ones(2*p,2*p,3));
   for c=1:3
    v=single(I(y0+(1:size(m,1)),x0+(1:size(m,2)),c));
    z=interp2(v,xx-x0,yy-y0,'linear',255);
    z(~mask)=255;rgb(:,:,c)=uint8(z);
   end
   images{j}=rgb;masks{j}=mask;continue
  end
  xx=round(xx);yy=round(yy);
  % Reuse the in-mask indices for all color channels and the output mask.
  pixels=find(xx>x0 & yy>y0 & xx<=x0+size(m,2) & yy<=y0+size(m,1));
  cropIndex=yy(pixels)-y0+(xx(pixels)-x0-1)*size(m,1);
  pixels=pixels(m(cropIndex));
  mask=false(size(X));mask(pixels)=true;masks{j}=mask;
  rgb=255*ones(2*p,2*p,3,'uint8');ind=yy(pixels)+(xx(pixels)-1)*size(bw,1);
  for c=0:2,rgb(pixels+c*numel(mask))=I(ind+c*numel(bw));end
  images{j}=rgb;
  if mod(j,32)==0
   if ~isempty(live),live('Rectifying pieces',images(j-31:j));end
   advance(.12+(.82*(pass-1)+.5*j/n)/numel(pitches));
  end
 end
 advance(.12+(.82*(pass-1)+.53)/numel(pitches));
 if isempty(reference)
  progress('Checking seam loops and rebuilding groups');
  frameHint=[];
  if pass>1 && ~feedback,frameHint=best.measuredFrame;end
  frameCost=[];
  R=jigsaw_auto.assembly.solvePieces(images,masks,[],[],live,policy,soft,audit,frameHint);
  if table && n<=256 && p>=24 && strcmp(policy,'auto') && all(R.layout(:))
   side=find(mod(n,1:floor(sqrt(n)))==0,1,'last');
   if side>=2 && all(isfinite(soft(:)))
    cluster=zeros(1,numel(areas));cluster(1:numel(island))=island;
    [L,R.frameSupport,frameCost,rimCost]=jigsaw_auto.assembly.fitFrame(images,masks,soft,[side n/side],1400,cluster(keep),centers,R.layout);
    if ~isempty(L),R.layout=L;end
    if n>80
     R.contactCost=frameCost;R.rimCost=rimCost;frameCost=[];
    end
    if ~isempty(frameCost) && ~isempty(live)
     R.contactCost=frameCost;R.rimCost=rimCost;
     [R.localCosts,R.localEdges]=mink(frameCost,8,2);
     R.evidence.partner=R.localEdges(:,1);
     R.evidence.frameScored=true;
    end
    R.initialSupport=R.support;
    R.support=R.frameSupport;
    R.mode='Candidate layout';
   end
  end
 else
  progress('Registering pieces against reference');
  R=jigsaw_auto.assembly.solvePieces(images,masks,[],reference,live);
 end
 % Break a square-count tie only with stronger support and a larger group.
 if feedback
  [R.residual,err]=jigsaw_auto.matching.seamResidual(R.layout,soft,images);
  R.bandMoves=0;
  if n>256 && isfinite(R.residual)
   D=jigsaw_auto.matching.stripCost(images,soft,jigsaw_auto.matching.contactModel(images,soft));
   [candidate,moves]=jigsaw_auto.assembly.stripReview(R.layout,D);
   if moves
    [residual,local]=jigsaw_auto.matching.seamResidual(candidate,soft,images);
    if residual<R.residual
     R.layout=candidate;R.residual=residual;err=local;R.bandMoves=moves;
    end
   end
  end
  % Compare both poses against the same observation before accepting
  % a refinement that also changed the measurement geometry.
  if pass==1
   originalCost=frameCost;
   if ~isempty(frameCost),originalRim=rimCost;end
  elseif ~isempty(originalCost) && all(R.layout(:)) && ...
    jigsaw_auto.assembly.frameEnergy(R.layout,originalCost,originalRim)>jigsaw_auto.assembly.frameEnergy(best.layout,originalCost,originalRim)+1e-7
   break
  end
  R.refinementPass=pass;
  if pass>1 && R.residual>=best.residual,break,end
 end
 if ~feedback && pass>1 && (~isfield(R,'closedSquares') || ...
     R.support<=best.support || R.closedSquares<best.closedSquares || ...
     (R.closedSquares==best.closedSquares && R.groups(1)<=best.groups(1)))
  break
 end
 if pass>1
  if audit,R.trace.initialScale=best.layout;end
  R.coarsePitch=best.workingPitch;
  R.coarseSupport=best.support;
 end
 [R.image,R.labels]=jigsaw_auto.reconstruction.composeLayout(R.layout,images,masks,live);
 % Under strong perspective a low seam residual can hide a clipped
 % observation. Measure retained area independently of contact scores.
 R.missingArea=0;
 if ~isempty(plane)
  coverage=cellfun(@nnz,masks)/p^2;
  R.missingArea=max(0,1-min(coverage)/median(coverage));
 end
 R.centers=centers;R.nativePitch=pitch;R.workingPitch=p;
 if ~isempty(live)
  % Keep the accepted rectification for interactive inspection without resampling.
  R.inspection=struct('tiles',{images},'masks',{masks},'transform',measured, ...
   'initialAreas',initialAreas,'keptAreas',areas(keep),'table',table,'noise',noise, ...
   'pass',pass,'feedback',feedback,'soft',single(soft),'varying',varying);
  if feedback && pass>1,R.inspection.previousResidual=best.residual;end
 end
 R.mode='Single sheet';
 if ~isempty(reference),R.mode=R.referenceInfo.message;end
 best=R;
 if ~feedback && ~isfield(R,'closedSquares'),break,end
end
R=best;advance(.94);
R.preview=jigsaw_auto.pixels.resize(bw,min(1,1200/max(size(bw))),'nearest');
end
function [x,y,a]=shoulders(u,v,p)
% Four square corners give an exact estimate for axis-aligned cuts.
[~,k]=max([u+v u-v -u+v -u-v],[],1);
if isequal(u(k(:))-min(u(k)),[p-1;p-1;0;0]) && isequal(v(k(:))-min(v(k)),[p-1;0;p-1;0])
 x=mean(u(k));y=mean(v(k));a=0;return
end
x0=mean(u);y0=mean(v);u=u-x0;v=v-y0;
angles=(-44:2:46)*pi/180;
for pass=1:2
 c=cos(angles);s=sin(angles);
 % Both axes use identical bins and angular samples.
 [score,d]=vote([u*c+v*s v*c-u*s],p);
 q=numel(angles);sx=score(1:q);sy=score(q+1:end);
 [~,k]=max(sx+sy-.001*abs(angles));a=angles(k);
 x=x0+d(k)*c(k)-d(q+k)*s(k);y=y0+d(q+k)*c(k)+d(k)*s(k);
 angles=a+(-2:.25:2)*pi/180;
end
end
function [score,d]=vote(z,p)
q=z-sign(z)*(p-1)/2;
r=ceil(p);bins=min(2*r+1,max(1,round(q)+r+1));
hist=accumarray(reshape(bins+(0:size(z,2)-1)*(2*r+1),[],1),1,[(2*r+1)*size(z,2) 1]);
[~,k]=max(reshape(hist,2*r+1,[]));d=k-r-1;
for i=1:2
 good=abs(q-d)<1.1;d=sum(q.*good)./max(1,sum(good));
end
score=sum(max(0,1-abs(q-d).^2));
end

function b=shoulderFit(x,y,p)
r=x-sign(x)*(p-1)/2;
ok=abs(r)<max(2,.055*p) & abs(y)>.25*p & abs(y)<.46*p;
b=zeros(3,1);
if nnz(ok)<8 || min(nnz(ok & x>0),nnz(ok & x<0))<3,return,end
D=[ones(nnz(ok),1) sign(x(ok)) y(ok)];
r=r(ok);
for k=1:3
 w=1./(1+(r-D*b).^2);
 b=(D'*(w.*D)+diag([1 2 p]))\(D'*(w.*r));
end
if abs(b(3))>.12,b(:)=0;end
end

function [local,plane] = projectedAreas(cc,keep,areas,dims)
coords = fliplr(componentCenters(cc,keep,dims)) - dims([2 1])/2;
[local,plane] = jigsaw_auto.geometry.areaPlane(coords/max(dims),areas(keep));
end

function centers=componentCenters(cc,ids,dims)
centers=zeros(numel(ids),2);
for i=1:numel(ids)
 [r,c]=ind2sub(dims,cc.PixelIdxList{ids(i)});
 centers(i,:)=[mean(r) mean(c)];
end
end

function ok=fitsPiece(pixels,dims,area)
[r,c]=ind2sub(dims,pixels);
ok=max(max(r)-min(r),max(c)-min(c))<=1.9*sqrt(area);
end

function c=bgColor(I)
c=median(reshape(single(I([1:3 end-2:end],:,:)),[],3),1);
end

function [cc,areas,island]=splitGroups(cc,areas,area,dims)
% Test a rotated rectangular island against the common piece pitch.
island=zeros(size(areas));
for j=find(areas>1.70*area & areas<32*area)
 [y,x]=ind2sub(dims,cc.PixelIdxList{j});P=[x y];P=P-mean(P);
 % Vote with the external contour. Tabs can bias an inertia axis.
 crop=false(max(y)-min(y)+3,max(x)-min(x)+3);
 crop(sub2ind(size(crop),y-min(y)+2,x-min(x)+2))=true;
 % A narrow bridge between otherwise separate pieces is not a rigid island.
 eroded=jigsaw_auto.pixels.shrink(crop,jigsaw_auto.pixels.footprint('disk',max(2,round(.09*sqrt(area))),0));
 parts=jigsaw_auto.pixels.components(eroded);
 strong=find(cellfun(@numel,parts.PixelIdxList)>.34*area);
 if numel(strong)>1
  seed=zeros(size(crop));
  for k=1:numel(strong),seed(parts.PixelIdxList{strong(k)})=k;end
  [~,near]=jigsaw_auto.pixels.distance(seed>0);labels=seed(near(crop));
  bins=accumarray(labels,1);
  if all(bins>.55*area & bins<1.55*area)
   pixels=find(crop);[cy,cx]=ind2sub(size(crop),pixels);
   original=sub2ind(dims,cy+min(y)-2,cx+min(x)-2);
   for k=1:numel(bins)
    dest=j;if k>1,dest=numel(areas)+1;end
    cc.PixelIdxList{dest}=original(labels==k);areas(dest)=bins(k);
   end
   continue
  end
 end
 [r,c]=find(jigsaw_auto.pixels.perimeter(crop));rim=[c r]-[mean(x)-min(x)+2 mean(y)-min(y)+2];
 theta=0:pi/180:pi/2-pi/180;votes=zeros(size(theta));
 for t=1:numel(theta)
  rot=[cos(theta(t)) -sin(theta(t));sin(theta(t)) cos(theta(t))];
  z=round(rim*rot);z=z-min(z)+1;
  votes(t)=sum(accumarray(z(:,1),1).^2)+sum(accumarray(z(:,2),1).^2);
 end
 [~,k]=max(votes);u=theta(k);V=[cos(u) -sin(u);sin(u) cos(u)];Z=P*V;
 % Ignore tabs and stray fibers when estimating the rectangular body.
 ordered=sort(Z,1);trim=max(1,round(.05*size(Z,1)));
 span=(ordered(end-trim+1,:)-ordered(trim,:)+1)/.9;
 cells=max(1,round(span/sqrt(area)));
 if prod(cells)<2 || abs(areas(j)/area-prod(cells))>.28*prod(cells)
  % Estimate a contiguous core when fibers distort the outer extent.
  if areas(j)<3*area,continue,end
  [cy,cx]=find(eroded);
  if isempty(cx),continue,end
  core=sort(([cx cy]-mean([cx cy]))*V,1);
  trim=max(1,round(.05*size(core,1)));
  span=(core(end-trim+1,:)-core(trim,:)+1)/.9+.18*sqrt(area);
  cells=max(1,round(span/sqrt(area)));
  if prod(cells)<2 || abs(areas(j)/area-prod(cells))>.28*prod(cells),continue,end
 end
 if any(abs(span./sqrt(area)-cells)>.55),continue,end
 step=sqrt(areas(j)/prod(cells));
 bins=1+floor(Z/step+cells/2);
 bins=min(cells,max(1,bins));
 index=bins(:,1)+(bins(:,2)-1)*cells(1);
 counts=accumarray(index,1,[prod(cells) 1]);
 if any(counts<=.54*area | counts>=1.68*area),continue,end
 pix=cc.PixelIdxList{j};
 for k=1:numel(counts)
  dest=j;if k>1,dest=numel(areas)+1;end
  island(dest)=j;cc.PixelIdxList{dest}=pix(index==k);areas(dest)=counts(k);
 end
end
cc.NumObjects=numel(areas);
end

function [cc,areas,keep]=includeComponents(cc,areas,keep,components)
keep=[keep numel(areas)+(1:numel(components))];
areas=[areas cellfun(@numel,components)];
cc.PixelIdxList=[cc.PixelIdxList components];
cc.NumObjects=numel(areas);
end
