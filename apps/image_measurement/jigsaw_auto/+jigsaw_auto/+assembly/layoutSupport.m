function [score,cycles,largest,shared]=layoutSupport(L,mate)
% Count reciprocal links actually realized in the assembled grid.
score=0;
for d=0:1
 u=L(2:end,:);v=L(1:end-1,:);
 ok=u>0 & v>0;u=u(ok);v=v(ok);u=u(:);v=v(:);
 a=4*floor((u-1)/4)+mod(u-1+d,4)+1;
 b=4*floor((v-1)/4)+mod(v+1+d,4)+1;
 linked=mate(a)==b & mate(b)==a;
 score=score+nnz(linked);
 if nargout>1
  ok(ok)=linked;
  if d==0,vertical=ok;else,horizontal=rot90(ok,-1);end
 end
 L=rot90(L);
end
if nargout>1
 closed=vertical(:,1:end-1) & vertical(:,2:end) & ...
     horizontal(1:end-1,:) & horizontal(2:end,:);
 cycles=nnz(closed);
 if nargout>3
  neighbors=conv2(double(closed),[0 1 0;1 0 1;0 1 0],'same');
  shared=nnz(closed & neighbors>0);
 end
end
if nargout>2
 % Components use only reciprocal contacts realized in this layout.
 n=numel(L);h=size(vertical,1)+1;
 [y,x]=find(vertical);v=y+(x-1)*h;
 u=find(horizontal);
 G=sparse([v(:);u(:)],[v(:)+1;u(:)+h],1,n,n);
 [~,~,blocks]=dmperm(G+G'+speye(n));
 largest=max(diff(blocks));
end
end
