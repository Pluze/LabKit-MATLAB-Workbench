function [gain,scores,preferNear]=seamScale(F,H,near)
% Probe independent paths around a corner. If both two-step paths reach
% the same oriented edge of the diagonal tile, they close a physical loop.
preferNear=false;N=size(H,1);p=size(H,2);
X=reshape(mean(reshape(F,N,2,[]),2),N,p/2,3);
Y=reshape(mean(reshape(H,N,2,[]),2),N,p/2);
Xr=reshape(flip(X,2),N,[]);X=reshape(X,N,[]);
Z=single([X Y]);B=single([Xr -fliplr(Y)]);
if N<=1024
 q=(1:N)';
else
 % Sample corners by content. Equal signatures can still break ties by order.
 key=[Z Z(turn((1:N)',1),:)];
 phase=double(key)*cos((1:size(key,2))'*sqrt(2));
 % Bound calibration work independently of the downstream shortlist.
 samples=256;
 if N>=4*2048,samples=512;end
 [~,q]=mink(mod(phase*sqrt(5),1),samples);
end
scales=2.^(-3:2);scores=zeros(size(scales));votes=zeros(numel(q),numel(scales));
for j=1:numel(scales)
 score=probe(scales(j));
 votes(:,j)=score;scores(j)=mean(score);
end
% Use the closest-to-unit gain within one paired standard error.
[~,best]=max(scores);
uncertainty=std(votes-votes(:,best),0,1)/sqrt(numel(q));
if numel(q)==N,uncertainty(:)=0;end
% Shrink uncertain changes toward the default in logarithmic units.
choices=find(scores>=scores(best)-max(1/numel(q),uncertainty));
[~,j]=min(abs(log2(scales(choices))));gain=scales(choices(j));
unit=find(scales==1);
if scores(best)-scores(unit)<2*uncertainty(unit)
 gain=sqrt(gain);
end
if nargin>=3 && ~isempty(near)
 % Compare sampling depths on the same corners at the unit scale.
 alt=reshape(mean(reshape(near,N,2,[]),2),N,p/2,3);
 Z(:,1:3*p/2)=reshape(alt,N,[]);
 B(:,1:3*p/2)=reshape(flip(alt,2),N,[]);
 delta=probe(1)-votes(:,unit);
 preferNear=mean(delta)>std(delta)/sqrt(numel(q));
end
 function score=probe(scale)
  Z(:,end-p/2+1:end)=scale*Y;
  B(:,end-p/2+1:end)=-scale*fliplr(Y);
  norms=sum(B.^2,2)';
  if numel(q)==N
   lookup=closest(q,4,norms);a=lookup([q;turn(q,1)],1);
   b=lookup([turn(a(1:N),-1);turn(a(N+1:end),1)],:);
  else
  a=closest([q;turn(q,1)],1,norms);
  b=closest([turn(a(1:numel(q)), -1);turn(a(numel(q)+1:end),1)],4,norms);
  end
  u=b(1:numel(q),:);v=b(numel(q)+1:end,:);
  % Disallow a folded path that revisits one of the three known tiles.
  first=ceil(a(1:numel(q))/4);second=ceil(a(numel(q)+1:end)/4);
  valid=first~=second & ceil(u/4)~=ceil(q/4) & ceil(u/4)~=second;
  score=zeros(numel(q),1);
  for k=1:4
   score=score+sum(valid(:,k).*(turn(u(:,k),-1)==v)./(k*(1:4)),2);
  end
 end
 function out=closest(rows,k,norms)
 out=zeros(numel(rows),k);
 for i=1:128:numel(rows)
  ix=i:min(i+127,numel(rows));r=rows(ix);
  % Store each query contiguously and mask only its four self edges.
  D=norms'-2*B*Z(r,:)';
  self=4*floor((r(:)'-1)/4)+N*(0:numel(r)-1);
  D(self+(1:4)')=inf;
  if k==1,[~,order]=min(D,[],1);else,[~,order]=mink(D,k,1);end
  out(ix,:)=order';
 end
 end
end
function t=turn(a,d)
t=a-mod(a-1,4)+mod(a-1+d,4);
end
