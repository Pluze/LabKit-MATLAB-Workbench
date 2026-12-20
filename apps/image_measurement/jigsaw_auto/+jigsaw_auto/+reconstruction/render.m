function [out,labels]=render(im,masks,L)
[R,K]=size(L);out=ones(100*R,100*K,3);labels=zeros(100*R,100*K,'uint32');
for y=1:R
 for x=1:K
 s=L(y,x);if s==0,continue,end
 i=ceil(s/4);r=mod(s-1,4);a=rot90(im{i},r);m=rot90(masks{i},r);[yy,xx]=find(m);Y=yy+(y-1)*100-40;X=xx+(x-1)*100-40;
 ok=Y>=1&Y<=100*R&X>=1&X<=100*K;src=sub2ind([181 181],yy(ok),xx(ok));dst=sub2ind([100*R 100*K],Y(ok),X(ok));
 labels(dst)=i;for ch=1:3,b=out(:,:,ch);c=a(:,:,ch);b(dst)=c(src);out(:,:,ch)=b;end
 end
end
end
