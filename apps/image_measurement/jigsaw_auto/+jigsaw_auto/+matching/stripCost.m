function D=stripCost(images,H,D)
% Compare ordered interior strips and signed contours in reflected coordinates.
p=size(H,2);n=numel(images);N=4*n;
q=round(.1*p):round(.9*p);
r=round(.08*p):round(.22*p);
Z=H(:,q)-median(H(:,[r p+1-r]),2);
Z=movmean(max(-.22,min(.22,Z)),3,2);
F=zeros(N,12,3,'single');
for k=1:n
 a=single(images{k})/255;
 for t=1:4
  e=4*k-4+t;
  row=round(.5*p-Z(e,:)*p)+max(2,round(.06*p));
  ix=row+(p/2+q-1)*2*p;
  for c=1:3
   b=a(:,:,c);
   v=mean(b(ix+(0:2)'),1);
   v=movmean(v,max(2,round(p/12)));
   F(e,:,c)=v(round(linspace(1,numel(q),12)));
  end
  a=rot90(a);
 end
end
Z=single(Z);
geom=max(0,sum(Z.^2,2)+sum(Z.^2,2)'+2*Z*fliplr(Z)')/numel(q);
X=reshape(F,N,[]);Y=reshape(flip(F,2),N,[]);
rgb=max(0,sum(X.^2,2)+sum(X.^2,2)'-2*X*Y')/size(X,2);
D=single(D)+log1p(geom/(.01+.5/p)^2)+2*log1p(rgb/.035^2);
% Discount easy-to-match edges by their robust local cost floor.
baseline=median(mink(D,8,2),2);
D=D-.5*(baseline+baseline');
end
