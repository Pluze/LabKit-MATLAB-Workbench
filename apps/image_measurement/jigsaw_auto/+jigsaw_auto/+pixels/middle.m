function y=middle(a,dims,mode)
p=(dims-1)/2;
b=jigsaw_auto.pixels.surround(a,p,mode);
[r,c]=ndgrid(0:dims(1)-1,0:dims(2)-1);
offset=r(:)+size(b,1)*c(:);
y=a;
for k=1:size(a,2)
    samples=b(offset+(1:size(a,1))+(k-1)*size(b,1));
    y(:,k)=median(samples,1)';
end
end
