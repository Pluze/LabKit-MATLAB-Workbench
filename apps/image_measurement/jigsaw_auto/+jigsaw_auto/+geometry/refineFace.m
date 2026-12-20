function face=refineFace(A,m)
% Local two-color unmixing with a bounded correction around the boundary.
b=double(m);inside=jigsaw_auto.pixels.shrink(b,ones(3));outside=1-jigsaw_auto.pixels.expand(b,ones(3));
K=ones(7);ni=conv2(inside,K,'same');no=conv2(outside,K,'same');
dotp=zeros(size(b));norm2=dotp;
for c=1:3
 v=double(A(:,:,c));
 fg=conv2(v.*inside,K,'same')./max(1,ni);
 bg=conv2(v.*outside,K,'same')./max(1,no);
 dotp=dotp+(v-bg).*(fg-bg);norm2=norm2+(fg-bg).^2;
end
w=(ni>0 & no>0 & inside==0 & outside==0).*norm2./(norm2+25^2);
face=b+w.*(max(0,min(1,dotp./max(1,norm2)))-b);
end
