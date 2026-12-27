function [bw,onMat,subtle,housing]=tableMask(I,mode)
onMat = false;
subtle = [];
housing = [];
if nargin<2 && jigsaw_auto.sourceFiles.hasMat(I)
    if nargout>2
        [bw,subtle,housing] = jigsaw_auto.sourceFiles.matMask(I);
    else
        bw = jigsaw_auto.sourceFiles.matMask(I);
    end
    if ~isempty(bw)
        onMat = true;
        return
    end
end
if nargin<2,mode=0;end
% Estimate substrate color locally. Use border statistics to suppress grain.
dims=size(I,[1 2]);
% Split a substrate boundary only when visible at both ends of the frame.
for dim=1:2
 if dim==1,V=I;else,V=permute(I,[2 1 3]);end
 if size(V,2)<200,continue,end
 band=round(.04*size(V,1));
 a=single(median(V(1:band,:,:),1));b=single(median(V(end-band+1:end,:,:),1));
 [jump,j]=max(min(max(abs(diff(a,1,2)),[],3),max(abs(diff(b,1,2)),[],3)));
 if jump>45 && min(j,size(V,2)-j)>.12*size(V,2)
  bw=[jigsaw_auto.sourceFiles.tableMask(V(:,1:j,:),mode) jigsaw_auto.sourceFiles.tableMask(V(:,j+1:end,:),mode)];
  if dim==2,bw=bw';end
  return
 end
end
% Measure distance to the substrate color distribution including grain.
samples=double(reshape(I([1:12 end-11:end],:,:),[],3));
center=median(samples);
for pass=1:3
 S=cov(samples)+diag([6 6 6])+ones(3)*24;
 W=chol(S)\eye(3);
 score=sum(((samples-center)*W).^2,2);
 samples=samples(score<25,:);
 center=mean(samples);
end
if mode==1 || mode==3
 % The finer noise floor preserves weak color differences on grainy tables.
 variance=.0001;
 if mode==3,variance=.000006;end
 bw=chromaticMask(I,samples,variance);return
end
small=jigsaw_auto.pixels.resize(I,192/max(dims),'bilinear');
bg=zeros(size(small),'single');
for c=1:3,bg(:,:,c)=jigsaw_auto.pixels.middle(small(:,:,c),[33 33],'symmetric');end
bg=jigsaw_auto.pixels.resize(bg,dims,'bilinear');
score=zeros(dims,'single');
for r=1:512:dims(1)
 rows=r:min(dims(1),r+511);
 A=reshape(single(I(rows,:,:))-bg(rows,:,:),[],3);
 score(rows,:)=reshape(sum((A*single(W)).^2,2),numel(rows),[]);
end
if mode==2
 mask=jigsaw_auto.pixels.box(min(score,40),3)>6;
 bw=jigsaw_auto.pixels.retain(jigsaw_auto.pixels.fill(jigsaw_auto.pixels.closeMask(jigsaw_auto.pixels.openMask(mask,ones(2)),ones(3)),'holes'),128);
 return
end
mask=score>12;
% A thin paint boundary can be visible even when RGB equals the table.
gray=single(jigsaw_auto.pixels.luminance(I));[gx,gy]=gradient(gray);
edge=hypot(gx,gy);
threshold=max(12,jigsaw_auto.assembly.qtl(edge([1:12 end-11:end],:),.997));
inside=jigsaw_auto.pixels.shrink(mask,ones(11));
if nnz(inside)>256 && median(edge(inside))>3
 mask=mask | jigsaw_auto.pixels.expand(edge>threshold,ones(2));
end
bw=jigsaw_auto.pixels.fill(jigsaw_auto.pixels.closeMask(jigsaw_auto.pixels.openMask(mask,ones(2)),ones(3)),'holes');
bw=jigsaw_auto.pixels.retain(bw,128);
cc=jigsaw_auto.pixels.components(bw);areas=cellfun(@numel,cc.PixelIdxList);
% A local median can follow dense artwork and flood the gaps between tiles.
% Fall back to the substrate observed at the frame in this case.
flooded=any(areas>.2*prod(dims));
if flooded
 bg=repmat(single(reshape(center,1,1,3)),dims);
end
if flooded || numel(areas)>32 && (median(areas)<1600 || numel(areas)>256)
 % Fine pieces need more permissive edge thresholds and spatial denoising.
 % Preserve the low-variance color axis of the background instead of
 % treating all channel noise as equally uncertain.
 W=chol(cov(samples)+.12*eye(3)+ones(3)*12);
 for r=1:512:dims(1)
  rows=r:min(dims(1),r+511);
  A=reshape(single(I(rows,:,:))-bg(rows,:,:),[],3);
  score(rows,:)=reshape(sum((A/single(W)).^2,2),numel(rows),[]);
 end
 score=jigsaw_auto.pixels.box(min(score,30),3);
 mask=score>7;
 bw=jigsaw_auto.pixels.retain(jigsaw_auto.pixels.fill(jigsaw_auto.pixels.closeMask(jigsaw_auto.pixels.openMask(mask,ones(3)),ones(2)),'holes'),128);
 % Rescue weak fragments where a sharp edge separates similar colors.
 candidates=jigsaw_auto.pixels.openMask(score>4,ones(3)) | edge>threshold;
 candidates=jigsaw_auto.pixels.fill(jigsaw_auto.pixels.closeMask(candidates,ones(3)),'holes');
 bw=recover(bw,candidates);
 cc=jigsaw_auto.pixels.components(bw);
 areas=cellfun(@numel,cc.PixelIdxList);
 if numel(areas)>64 && any(areas>32*median(areas)) && max(areas)<.2*prod(dims)
  % Estimate grain along the dominant border color axis. Reject local
  % background estimates outside the observed substrate distribution.
  [V,~,~]=svd(cov(samples));axis=single(V(:,1));
  for r=1:512:dims(1)
   rows=r:min(dims(1),r+511);
   A=reshape(single(I(rows,:,:)),[],3)-single(center);
   residual=A-(A*axis)*axis';
   score(rows,:)=reshape(sum((residual/single(W)).^2,2),numel(rows),[]);
  end
  alt=jigsaw_auto.pixels.retain(jigsaw_auto.pixels.fill(jigsaw_auto.pixels.closeMask(jigsaw_auto.pixels.openMask(jigsaw_auto.pixels.box(min(score,40),3)>10,ones(3)),ones(2)),'holes'),128);
  altCC=jigsaw_auto.pixels.components(alt);sizes=cellfun(@numel,altCC.PixelIdxList);
  count=@(z)nnz(z>.54*median(areas) & z<1.68*median(areas));
  if count(sizes)>count(areas),bw=alt;cc=altCC;end
 end
 if any(cellfun(@numel,cc.PixelIdxList)>.2*prod(dims))
  bw=chromaticMask(I,samples,.0001);
 end
else
 % Find components lost against an almost identical substrate.
 alt=jigsaw_auto.pixels.openMask(score>5,ones(2)) | edge>max(6,threshold*.65);
 bw=recover(bw,jigsaw_auto.pixels.fill(jigsaw_auto.pixels.closeMask(alt,ones(4)),'holes'));
 % Compare independent substrate estimates using repeated body areas.
 % Large touching islands and tiny debris do not define nominal pitch.
 if ~isempty(areas) && (max(areas)>2*median(areas) || nnz(bw)<.08*numel(bw))
  alt=chromaticMask(I,samples,.0001);
  if regularity(alt)>regularity(bw),bw=alt;end
 end
end
end

function bw=recover(bw,alt)
cc=jigsaw_auto.pixels.components(bw);area=cellfun(@numel,cc.PixelIdxList);
base=median(area(area>=256));
if isempty(base)||~isfinite(base),return,end
valid=find(area>=.72*base);
trusted=false(size(bw));
for k=valid,trusted(cc.PixelIdxList{k})=true;end
pieces=jigsaw_auto.pixels.components(alt);
for k=1:pieces.NumObjects
 points=pieces.PixelIdxList{k};
 if numel(points)<.72*base || numel(points)>1.4*base || any(trusted(points)),continue,end
 [y,x]=ind2sub(size(bw),points);
 if max(max(y)-min(y),max(x)-min(x))<1.7*sqrt(base)
  bw(points)=true;
 end
end
end

function score=regularity(bw)
cc=jigsaw_auto.pixels.components(bw);a=cellfun(@numel,cc.PixelIdxList);
a=a(a>=256);score=0;if numel(a)<3,return,end
ratio=a/median(a);
score=sum(exp(-.5*(log(ratio)/.25).^2))*sqrt(median(a));
end

function bw=chromaticMask(I,samples,variance)
dims=size(I,[1 2]);score=zeros(dims,'single');
  % Suppress luminance variation by measuring chromaticity against the rim.
  ref=samples./max(1,mean(samples,2));
  W=single(chol(cov(ref)+eye(3)*variance));
  for r=1:512:dims(1)
   rows=r:min(dims(1),r+511);
   A=reshape(single(I(rows,:,:)),[],3);
   A=A./max(1,mean(A,2))-single(mean(ref));
   score(rows,:)=reshape(sum((A/W).^2,2),numel(rows),[]);
  end
  mask=jigsaw_auto.pixels.box(min(score,40),3)>12;
  bw=jigsaw_auto.pixels.retain(jigsaw_auto.pixels.fill(jigsaw_auto.pixels.closeMask(jigsaw_auto.pixels.openMask(mask,ones(3)),ones(2)),'holes'),128);
end
