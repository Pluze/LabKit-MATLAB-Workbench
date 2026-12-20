function [L,support,combined,flat]=fitFrame(images,masks,H,grid,width,cluster,centers,seed)
% Compare complementary contours and interior color strips under a bijection.
Hsrc=H;n=numel(images);N=4*n;p=size(H,2);q=round(.22*p):round(.78*p);
outer=[round(.08*p):round(.23*p) round(.77*p):round(.92*p)];
H=movmean(H-median(H(:,outer),2),3,2);
H=H(:,q);H=max(-.22,min(.22,H));
q=round(.08*p):round(.92*p);
F=zeros(N,numel(q),3);w=round(p*.25);
U=zeros(N,2*w,numel(q));
for k=1:n
 a=labkit.image.im2double(images{k});mask=masks{k};
 for r=1:4
  z=a(p/2-w+1:p/2+w,p/2+q,:);m=mask(p/2-w+1:p/2+w,p/2+q,:);mask=rot90(mask);
  e=4*k-4+r;U(e,:,:)=m;
  [~,v]=max(movsum(m,[0 4],1)==5,[],1);
  index=min(2*w-2,v+2)+(0:numel(q)-1)*2*w;
  for c=1:3
   b=z(:,:,c);F(e,:,c)=(b(index)+b(index+1)+b(index+2))/3;
  end
  a=rot90(a);
 end
end
F=movmean(F,5,2);
X=reshape(F,N,[]);Y=reshape(flip(F,2),N,[]);
color=sqrt(max(0,sum(X.^2,2)+sum(Y.^2,2)'-2*X*Y')/size(X,2));
U=movmean(movmean(U,3,2),3,3);
V=1-flip(flip(U,2),3);
shape=inf(N);
q=round(.16*p):round(.68*p);
for off=-3:3
 X=reshape(U(:,5:end-4,q),N,[]);Y=reshape(V(:,5+off:end-4+off,q),N,[]);
 shape=min(shape,max(0,sum(X.^2,2)+sum(Y.^2,2)'-2*X*Y')/size(X,2));
end
D=log1p(shape/.018)+log1p((color/.08).^2);
if median(color(:))<.16
 % Smooth paint is sensitive to shadow near the cut. Sample deeper.
 q=round(.22*p):round(.78*p);F=zeros(N,numel(q),3);
 for k=1:n
  a=labkit.image.im2double(images{k});
  for r=1:4
   F(4*k-4+r,:,:)=mean(a(p/2+round(.14*p):p/2+round(.23*p),p/2+q,:),1);
   a=rot90(a);
  end
 end
 F=movmean(F,5,2);X=reshape(F,N,[]);Y=reshape(flip(F,2),N,[]);
 color=sqrt(max(0,sum(X.^2,2)+sum(Y.^2,2)'-2*X*Y')/size(X,2));
 shape=sqrt(max(0,sum(H.^2,2)+sum(H.^2,2)'+2*H*fliplr(H)')/size(H,2));
 D=log1p((shape/.022).^2)+log1p((color/.09).^2);
end
[Q,rim]=jigsaw_auto.matching.contactModel(images,Hsrc);
primary=(D+Q)/2;secondary=(3*D+Q)/4;
idx=(1:N)';id=ceil(idx/4);primary(id==id')=inf;secondary(id==id')=inf;
flat=log1p(mean(min(abs(H),.09).^2,2)/.016^2);
if n<=80,flat=log1p(mean(H.^2,2)/.016^2);end
% Reward links supported by neighboring cells of an observed rigid island.
for k=find(cluster>0)
 for j=find(cluster==cluster(k) & (1:n)>k)
  delta=centers(j,1:2)-centers(k,1:2);
  if norm(delta)>1.28*p,continue,end
  a=4*k-3+mod(round((atan2(delta(2),delta(1))-centers(k,3))/(pi/2))+1,4);
  b=4*j-3+mod(round((atan2(-delta(2),-delta(1))-centers(j,3))/(pi/2))+1,4);
  primary(a,b)=0;primary(b,a)=0;secondary(a,b)=0;secondary(b,a)=0;flat([a b])=8;
 end
end
% Evaluate all layouts with the same aligned contour and color evidence.
V=jigsaw_auto.matching.alignedContacts(images,masks,Hsrc);
combined=(V+primary)/2;
combined(primary==0)=0;
[~,mate]=min(combined,[],2);
if n>80
 L=jigsaw_auto.assembly.frontier(Q,rim,grid,800);
 if isempty(L),L=seed;end
 alt=jigsaw_auto.assembly.frontier(secondary,flat,grid,400);
 if ~isempty(alt) && jigsaw_auto.assembly.frameEnergy(alt,primary,flat)<jigsaw_auto.assembly.frameEnergy(L,primary,flat),L=alt;end
 if min(size(L))>=3,L=jigsaw_auto.assembly.rebuild(L,secondary,flat,900);end
 incumbent=L;
 candidates={L,alt,seed,jigsaw_auto.assembly.frontier(combined,flat,grid,800), ...
  jigsaw_auto.assembly.searchFrame(combined,flat,grid,400), ...
  jigsaw_auto.assembly.searchFrame(V,flat,grid,400)};
else
 candidates={jigsaw_auto.assembly.searchFrame(primary,flat,grid,width), ...
  jigsaw_auto.assembly.searchFrame(secondary,flat,grid,width), ...
  jigsaw_auto.assembly.searchFrame(combined,flat,grid,width), ...
  jigsaw_auto.assembly.searchFrame(V,flat,grid,width)};
end
L=seed;best=inf;
for i=1:numel(candidates)
 if isempty(candidates{i}) || ~isequal(sort(size(candidates{i})),sort(grid)),continue,end
 candidate=jigsaw_auto.assembly.polishFrame(candidates{i},combined,flat);
 score=jigsaw_auto.assembly.frameEnergy(candidate,combined,flat);
 if score<best,best=score;L=candidate;end
end
if n>80
 L=jigsaw_auto.assembly.verifyExchange(incumbent,L,mate,primary,flat);
end
support=jigsaw_auto.assembly.layoutSupport(L,mate);
end
