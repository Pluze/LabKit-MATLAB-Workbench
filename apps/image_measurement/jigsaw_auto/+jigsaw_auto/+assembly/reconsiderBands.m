function [L,released]=reconsiderBands(L,D,mate,A,B)
% Compare complete band permutations without using candidate ranks to vote.
% A move must improve each interior scale and the original boundary residual.
released=0;
for axis=1:2
 M=L;if axis==2,M=M';end
 h=size(M,1);w=size(M,2);d=3-axis;
 a=M-mod(M-1,4)+mod(M-1+d,4);b=M-mod(M-1,4)+mod(M+1+d,4);
 x=a(1:end-1,:);y=b(2:end,:);
 locked=mate(x)==y & mate(y)==x;
 loss=distance(D,x,y);
 if any(~isfinite(loss(:))),continue,end
 [~,weak]=maxk(sum(loss,2),min(h-1,10));
 cuts=sort([0;weak;h]);m=numel(cuts);
 [l,r]=ndgrid(1:m);l=l(:);r=r(:);
 valid=l>1 & r<m & l~=r;
 tab=zeros(m*m,2);
 tab(valid,:)=distance(D,a(cuts(l(valid)),:),b(cuts(r(valid))+1,:));
 T=nchoosek(1:m,3);i=T(:,1);j=T(:,2);k=T(:,3);
 delta=tab(i+(j-1)*m,:)+tab(k+(i-1)*m,:)+tab(j+(k-1)*m,:);
 for z=1:3
  t=cuts(T(:,z));ok=t>0 & t<h;
  delta(ok,:)=delta(ok,:)-loss(t(ok),:);
 end
 [~,rank]=sort(max(delta,[],2));
 for q=reshape(rank(1:min(4,end)),1,[])
  if any(delta(q,:)>=0),break,end
  t=cuts(T(q,:));order=[1:t(1) t(2)+1:t(3) t(1)+1:t(2) t(3)+1:h];
  gone=t(t>0 & t<h);join=find(diff(order)~=1);
  u=a(order(join),:);v=b(order(join+1),:);
  old=x(gone,:);other=y(gone,:);
  % Reject concentrated improvements and require distributed support.
  before=jigsaw_auto.matching.interiorLoss(D,old,other);after=jigsaw_auto.matching.interiorLoss(D,u,v);
  if any(sum(sum(after,1)<sum(before,1),2)<=w/2,'all'),continue,end
  if sum((A(u,:)-B(v,:)).^2,'all')>=sum((A(old,:)-B(other,:)).^2,'all'),continue,end
  if nnz(mate(u)==v & mate(v)==u)<nnz(locked(gone,:)),continue,end
  released=released+nnz(locked(gone,:));M=M(order,:);break
 end
 if axis==2,L=M';else,L=M;end
end
end
function d=distance(D,x,y)
d=reshape(sum(jigsaw_auto.matching.interiorLoss(D,x,y),2),[],2);
end
