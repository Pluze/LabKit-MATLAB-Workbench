function [L,moves]=stripReview(L,D)
% Search all exchanges of consecutive full-width bands. Internal contacts
% stay fixed, so only three directed joins change in each exchange.
moves=0;N=size(D,1);
if numel(L)*4~=N || ~all(L(:)),return,end
D=single(D);base=median(mink(D,8,2),2);
gain=base-D;
gain=min(gain,gain');
gain=max(-1,min(4,gain));gain(~isfinite(D))=-inf;
for sweep=1:4
 prior=moves;
 for axis=1:2
  M=L;if axis==2,M=M';end
  h=size(M,1);if h<4 || h>128,continue,end
  % Top and bottom frame membership is invariant.
  in=4*floor((M-1)/4)+mod(M-1+3*(axis-1),4)+1;
  out=4*floor((in-1)/4)+mod(in+1,4)+1;
  W=zeros(h);
  for j=1:size(M,2)
   W=W+double(gain(out(:,j),in(:,j)));
  end
  cuts=nchoosek(1:h-1,3);a=cuts(:,1);b=cuts(:,2);c=cuts(:,3);
  edge=@(s,t)W(s+h*(t-1));
  before=edge(a,a+1)+edge(b,b+1)+edge(c,c+1);
  after=edge(a,b+1)+edge(c,a+1)+edge(b,c+1);
  [delta,k]=max(after-before);
  if delta<=0,continue,end
  order=[1:a(k) b(k)+1:c(k) a(k)+1:b(k) c(k)+1:h];
  M=M(order,:);if axis==2,L=M';else,L=M;end
  moves=moves+1;
 end
 if prior==moves,break,end
end
end
