function D=alignedContacts(images,masks,H)
% Compare colors just inside the observed cut. Integrate the mismatch
% over a strip after a small, penalized translation in both directions.
p=size(H,2);N=size(H,1);q=round(.05*p):round(.95*p);
W=round(.32*p);h=2*W+1;idx=p/2+q;
F=zeros(N,numel(q),3);X=zeros(h,numel(q),N);
for i=1:N/4
 a=labkit.image.im2double(images{i});m=masks{i};
 for d=1:4
  k=4*i-4+d;
  z=m(p/2+(-W:W),idx);
  X(:,:,k)=jigsaw_auto.pixels.gaussian(double(z),1);
  [~,v]=max(movsum(z,[0 5],1)==6,[],1);
  pos=(idx-1)*2*p+p/2-W-1+v;
  for c=1:3
   b=a(:,:,c);
   F(k,:,c)=median(b(pos+(2:5)'),1);
  end
  m=rot90(m);a=rot90(a);
 end
end
F=movmean(F,3,2);
C=zeros(N);
for k=1:N
 C(k,:)=mean(log1p(mean((F-flip(F(k,:,:),2)).^2,3)/.045^2),2);
end
Y=1-flip(flip(X,1),2);S=inf(N);q=4:size(X,2)-3;r=5:h-4;
x=reshape(X(r,q,:),[],N);
for dx=-2:2
 for dy=-3:3
  y=reshape(Y(r+dy,q+dx,:),[],N);
  loss=(sum(x.^2)'+sum(y.^2)-2*x'*y)/size(x,1);
  S=min(S,loss+.0005*(dx^2+dy^2));
 end
end
S=log1p(max(0,S+S')/.012);D=C+S;
D(ceil((1:N)'/4)==ceil((1:N)/4))=inf;
end
