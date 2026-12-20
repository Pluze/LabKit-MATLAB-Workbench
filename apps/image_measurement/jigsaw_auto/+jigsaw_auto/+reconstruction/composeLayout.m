function [image,labels]=composeLayout(L,images,masks,live)
% Rotate coordinates once per pitch and preserve piece overwrite order.
grid=size(L);p=size(images{1},1)/2;
h=grid(1)*p;w=grid(2)*p;
image=ones(h,w,3,'single');
if nargout>1,labels=zeros(h,w,"uint32");end
[Y,X]=ndgrid(1:2*p);u=Y(:);v=X(:);
dy=[u 2*p+1-v 2*p+1-u v]-p/2;
dx=[v u 2*p+1-v 2*p+1-u]-p/2;
offset=dy+h*(dx-1);
lut=jigsaw_auto.pixels.singlePixels(uint8(0:255));
for i=1:numel(L)
 if L(i)==0,continue,end
 if ~isempty(live)&&mod(i,64)==0,live('Compositing pieces',image);end
 [y,x]=ind2sub(grid,i);k=ceil(L(i)/4);r=mod(L(i)-1,4)+1;
 src=find(masks{k});a=images{k};
 if y==1||y==grid(1)||x==1||x==grid(2)
  yy=dy(src,r)+(y-1)*p;xx=dx(src,r)+(x-1)*p;
  src=src(yy>0 & xx>0 & yy<=h & xx<=w);
 end
 dst=offset(src,r)+(x-1)*p*h+(y-1)*p;
 if nargout>1,labels(dst)=k;end
 if isa(a,'uint8')
  for j=0:2,image(dst+j*h*w)=lut(1+double(a(src+j*4*p*p)));end
 else
  a=jigsaw_auto.pixels.singlePixels(a);
  for j=0:2,image(dst+j*h*w)=a(src+j*4*p*p);end
 end
end
end
