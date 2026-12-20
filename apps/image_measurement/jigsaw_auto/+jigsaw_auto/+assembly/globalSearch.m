function [L,E]=globalSearch(L,C,f,seed,iterations,progress,region,advance,period,watch)
if nargin<10,watch=[];end
% Native rigid-region annealing: targeted adjacent seam, tile swaps, rotated
% block exchanges, region turns and strip cyclic moves. No external runtime.
if nargin<8||isempty(advance),advance=@(~)[];end
if nargin<6,progress=@(~)[];end
if nargin<7,region=[];end
if nargin<5,iterations=3500000;end
if nargin<4,seed=74;end
[R,K]=size(L);N=numel(f);M=R*K;[S,B]=jigsaw_auto.assembly.layoutModel(L,C,f,.5);
for g=1:4,S{g}(~isfinite(S{g}))=1e4;end
candidates=cell(4,1);for g=1:4,[~,candidates{g}]=mink(S{g},min(16,N),2);end
rngs=RandStream('mt19937ar','Seed',seed);best=L;current=L;E=score(L);e=E;
% Short cooling cycles allow early exit after repeated stagnant restarts.
if nargin<9||isempty(period)
 period=12000;
 if ~isempty(region),period=1500;end
end
stale=0;previous=inf;
for it=0:iterations-1
 j=mod(it,period);T=.045+1.0*(1-j/period)^1.8;
 if j==0
  if E<previous-1e-7,stale=0;else,stale=stale+1;end
  if stale>=3,break,end
  if ~isempty(watch),watch(best);end
  previous=E;advance(it/iterations);
  current=best;e=E;
  if mod(it,10*period)==0,progress(sprintf('Search seed %d | cycle %d | objective %.3f',seed,1+it/period,E));end
 end
 A=current;mode=randi(rngs,100);a=randi(rngs,M);b0=randi(rngs,M);sa=A(a);sb=A(b0);
 [y,x]=ind2sub([R K],a);[z,t]=ind2sub([R K],b0);
 if mode<=28
  g=randi(rngs,4);dy=[-1 0 1 0];dx=[0 1 0 -1];ny=y+dy(g);nx=x+dx(g);if ny<1||ny>R||nx<1||nx>K,continue,end
  b0=sub2ind([R K],ny,nx);v=candidates{g}(sa,randi(rngs,min(10,N)));c=find(ceil(A/4)==ceil(v/4),1);if isempty(c)||c==a,continue,end
  A(b0)=v;
  if c~=b0,A(c)=4*floor((current(b0)-1)/4)+randi(rngs,4);end
 elseif mode<=52
  A(a)=4*floor((sb-1)/4)+randi(rngs,4);if a~=b0,A(b0)=4*floor((sa-1)/4)+randi(rngs,4);end
 elseif mode<=79
  h=randi(rngs,min(3,R));w=randi(rngs,min(4,K));
  if y+h-1>R||z+h-1>R||x+w-1>K||t+w-1>K||~(y+h<=z||z+h<=y||x+w<=t||t+w<=x),continue,end
  a0=current(y:y+h-1,x:x+w-1);b1=current(z:z+h-1,t:t+w-1);k=2*(randi(rngs,2)-1);
  aa=rot90(a0,k);bb=rot90(b1,k);A(y:y+h-1,x:x+w-1)=4*floor((bb-1)/4)+mod(bb-1+k,4)+1;A(z:z+h-1,t:t+w-1)=4*floor((aa-1)/4)+mod(aa-1+k,4)+1;
 elseif mode<=92
  h=randi(rngs,min(4,R));w=randi(rngs,min(4,K));if y+h-1>R||x+w-1>K,continue,end
  v=rot90(current(y:y+h-1,x:x+w-1),2);A(y:y+h-1,x:x+w-1)=4*floor((v-1)/4)+mod(v-1+2,4)+1;
 else
  if randi(rngs,2)==1
   y=randi(rngs,R);ab=sort(randi(rngs,K,[1 2]));A(y,ab(1):ab(2))=circshift(A(y,ab(1):ab(2)),2*randi(rngs,2)-3,2);
  else
   x=randi(rngs,K);ab=sort(randi(rngs,R,[1 2]));A(ab(1):ab(2),x)=circshift(A(ab(1):ab(2),x),2*randi(rngs,2)-3,1);
  end
 end
 ne=score(A);if ne<e||rand(rngs)<exp((e-ne)/T),current=A;e=ne;if e<E,E=e;best=A;end,end
end
if isempty(region),[L,E]=jigsaw_auto.assembly.blockRefine(best,C,f,.5);else,L=best;E=score(L);end
 function v=score(A)
  v=sum(B(sub2ind(size(B),(1:M)',A(:))));u=A(:,1:end-1);w=A(:,2:end);v=v+sum(S{2}(sub2ind([N N],u(:),w(:))));u=A(1:end-1,:);w=A(2:end,:);v=v+sum(S{3}(sub2ind([N N],u(:),w(:))));
  if ~isempty(region),[p,q]=jigsaw_auto.assembly.RegionLayout.factors(A,region.Z,region.T,region.ok);v=v+region.weight*sum(p(:))+.15*sum(q(:));if isfield(region,'model'),p=jigsaw_auto.matching.ArtworkPrior.cost(A,region.model);v=v+2*sum(p(:));end,end
 end
end
