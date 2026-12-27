function [score,perPiece]=seamResidual(L,H,images)
% Evaluate every hypothesis in the same normalized coordinates.
p=size(H,2);n=numel(images);score=inf;perPiece=ones(n,1);
identities = sort(ceil(L(L>0)/4));
if ~isequal(identities(:),(1:n)') || any(~isfinite(H(:)))
    return
end
q=round(.17*p):round(.83*p);
r=round(.08*p):round(.22*p);
Z=H(:,q)-median(H(:,[r p+1-r]),2);Z=max(-.24,min(.24,Z));
F=zeros(4*n,numel(q),3);
for j=1:n
 A=labkit.image.im2double(images{j});
 for d=1:4
  e=4*j-4+d;
  k=round((.5-Z(e,:))*p)+max(2,round(.07*p))+2*p*(p/2+q-1);
  for c=1:3
   C=A(:,:,c);F(e,:,c)=mean(C(k+(0:2)'),1);
  end
  A=rot90(A);
 end
end
F=movmean(F,5,2);
loss=nan(4*n,1);
for d=0:3
 E=4*floor((L-1)/4)+mod(L-1+d,4)+1;
 exterior = E(1,L(1,:)>0);
 loss(exterior)=log1p(mean(Z(exterior,:).^2,2)/.018^2);
 if d<2
  a=E(2:end,:);b=E(1:end-1,:);a=a(:);b=b(:);
  observed = a>0 & b>0;
  a = a(observed);
  b = b(observed);
  b=4*floor((b-1)/4)+mod(b+1,4)+1;
  shape=mean((Z(a,:)+fliplr(Z(b,:))).^2,2);
  color=mean((F(a,:,:)-flip(F(b,:,:),2)).^2,[2 3]);
  loss(a)=log1p(shape/.025^2)+log1p(color/.10^2);loss(b)=loss(a);
 end
 L=rot90(L);
end
% A missing neighbor supplies no contour or color residual. Impute
% the mean measured loss, never zero. Charge for missing support
% separately, once per vacant site rather than once per exposed side.
if ~any(isfinite(loss))
    return
end
if any(isnan(loss))
    loss(isnan(loss)) = mean(loss(isfinite(loss)));
end
perPiece=mean(reshape(loss,4,n),1)';
score=mean(perPiece)+.25*mean(maxk(perPiece,ceil(n/10)))+abs(log(size(L,1)/size(L,2)))*.1+nnz(L==0)/numel(L);
end
