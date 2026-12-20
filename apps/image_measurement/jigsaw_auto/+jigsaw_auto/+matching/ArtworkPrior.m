classdef ArtworkPrior
% Self-supervised multi-piece artwork appearance prior. Learns only from intact
% interiors in imported photos, holds out every fifth piece for calibration.
% No neural weights, external image corpus, or reference puzzle.
methods (Static)
function M=train(im,m)
h=24;n=numel(im);samples=(40+h+2):9:(140-h-1);capacity=n*numel(samples)^2;pos=zeros(capacity,69);valid=pos;rawValid=zeros(capacity,64);training=0;held=0;C=zeros(4*n,4,2,2,4);W=zeros(4*n,4);corners=[40 40;140 40;140 140;40 140];
for i=1:n
 a=im{i};b=m{i};v=mean(a,3);a=cat(3,a-v,.5*v);
 for y=samples
  for x=samples
  [p,q]=pool(a,b,x,y,h);
  if min(q(:))>.95
   f=describe(p);if mod(i-1,5)==0,held=held+1;valid(held,:)=f;rawValid(held,:)=reshape(p,1,64);else,training=training+1;pos(training,:)=f;end
  end
  end
 end
 for k=0:3
  a0=rot90(a,k);b0=rot90(b,k);j=4*(i-1)+k+1;
  for c=1:4
   [p,q]=pool(a0,b0,corners(c,1),corners(c,2),h);
   if c==1,ys=3:4;xs=3:4;elseif c==2,ys=3:4;xs=1:2;elseif c==3,ys=1:2;xs=1:2;else,ys=1:2;xs=3:4;end
   C(j,c,:,:,:)=reshape(p(ys,xs,:),1,1,2,2,4);w=q(ys,xs);W(j,c)=mean(w(:));
  end
 end
end
pos=pos(1:training,:);valid=valid(1:held,:);rawValid=rawValid(1:held,:);
M=struct('corner',C,'confidence',W,'enabled',false,'positive',NaN,'negative',NaN);if size(pos,1)<40||size(valid,1)<10,return,end
mu=mean(pos,1);[~,S,V]=svd(pos-mu,'econ');s=diag(S);k=min(numel(s),18);A=V(:,1:k)./sqrt(s(1:k)'.^2/max(1,size(pos,1)-1)+.025);F=(pos-mu)*A;
% Deterministic k-means++ and Lloyd updates (base MATLAB only).
K=min(24,floor(size(F,1)/10));r=RandStream('mt19937ar','Seed',513);cent=zeros(K,k);cent(1,:)=F(randi(r,size(F,1)),:);d=inf(size(F,1),1);
for j=2:K
 d=min(d,sum((F-cent(j-1,:)).^2,2));t=rand(r)*sum(d);p=find(cumsum(d)>=t,1);if isempty(p),p=1;end;cent(j,:)=F(p,:);
end
for it=1:25
 [~,labels]=min(distance(F,cent),[],2);
 for j=1:K,x=F(labels==j,:);if ~isempty(x),cent(j,:)=mean(x,1);end,end
end
[~,labels]=min(distance(F,cent),[],2);variance=ones(1,K);
for j=1:K,x=F(labels==j,:)-cent(j,:);if ~isempty(x),variance(j)=max(.12,mean(x(:).^2));end,end
% Validation patches held out by source piece. Shuffle two quadrants to synthesize
% broken regions without consuming any true assembled puzzle.
raw=rawValid;ix=reshape(1:64,4,4,4);u=ix(1:2,3:4,:);v=ix(3:4,1:2,:);raw(:,u(:))=rawValid(randperm(r,size(valid,1)),u(:));raw(:,v(:))=rawValid(randperm(r,size(valid,1)),v(:));mix=valid;for j=1:size(raw,1),mix(j,:)=describe(reshape(raw(j,:),4,4,4));end
p=likelihood(valid,mu,A,cent,variance);q=likelihood(mix,mu,A,cent,variance);M.mu=mu;M.A=A;M.cent=cent;M.variance=variance;M.positive=median(p);M.negative=median(q);M.scale=max(.2,M.negative-M.positive);M.enabled=M.negative>M.positive;
end
function c=cost(L,M)
[R,K]=size(L);c=zeros(R-1,K-1);if ~M.enabled,return,end
a=L(1:end-1,1:end-1);b=L(1:end-1,2:end);d=L(2:end,2:end);e=L(2:end,1:end-1);ok=a(:)>0&b(:)>0&d(:)>0&e(:)>0;a=a(ok);b=b(ok);d=d(ok);e=e(ok);n=numel(a);if n==0,return,end
p=zeros(n,4,4,4);p(:,1:2,1:2,:)=reshape(M.corner(a,3,:,:,:),n,2,2,4);p(:,1:2,3:4,:)=reshape(M.corner(b,4,:,:,:),n,2,2,4);p(:,3:4,1:2,:)=reshape(M.corner(e,2,:,:,:),n,2,2,4);p(:,3:4,3:4,:)=reshape(M.corner(d,1,:,:,:),n,2,2,4);
v=reshape(p,n,16,4);mu=mean(v,2);v=reshape(v-mu,n,64);s=sqrt(mean(v.^2,2));desc=[v./(s+.1),.8*reshape(mu,n,4),.4*log1p(10*s)];z=likelihood(desc,M.mu,M.A,M.cent,M.variance);
conf=min([M.confidence(a,3),M.confidence(b,4),M.confidence(e,2),M.confidence(d,1)],[],2);c(ok)=conf.*max(-1,min(5,(z-M.positive)/M.scale));
end
end
end
function D=distance(a,b),D=max(0,sum(a.^2,2)+sum(b.^2,2)'-2*a*b');end
function y=likelihood(X,mu,A,cent,variance),g=(X-mu)*A;d=distance(g,cent)/size(g,2);y=min(d./variance+log(variance),[],2);end
function f=describe(p)
v=reshape(p,16,4);mu=mean(v,1);v=v-mu;d=sqrt(mean(v(:).^2));f=[reshape(v/(d+.1),1,64),.8*mu,.4*log1p(d*10)];
end
function [p,q]=pool(a,b,x,y,h)
k=h/2;p=zeros(4,4,4);q=zeros(4);
for i=1:4
 for j=1:4
 ys=y-h+(i-1)*k+(1:k);xs=x-h+(j-1)*k+(1:k);m=b(ys,xs);q(i,j)=mean(m(:));if any(m(:)),v=reshape(a(ys,xs,:),[],4);p(i,j,:)=reshape(mean(v(m(:),:),1),1,1,4);end
 end
end
end
