function [D,flat]=contactModel(images,H)
% Estimate shoulder-relative centroid, width and area for each edge.
p=size(H,2);n=numel(images);N=4*n;
q=round(.18*p):round(.82*p);
r=round(.08*p):round(.23*p);
a=median(H(:,r),2);b=median(H(:,p+1-r),2);
x=(q-.5)/p-.5;
Y=movmean(H(:,q)-(a+b)/2-(b-a).*x/.70,3,2);
sg=sign(sum(Y,2));flat=mean(Y.^2,2);
V=max(0,Y.*sg-.035);
m=sum(V,2)+eps;mu=V*x'./m;
width=sqrt(sum(V.*(x-mu).^2,2)./m);
depth=sum(V.^2,2)./m;
features=[width depth];
for side=[-1 1]
 select=sg==side & flat>median(flat)/4;
 if nnz(select)<4,continue,end
 features(sg==side,:)=features(sg==side,:)-median(features(select,:),1);
end
F=zeros(N,3);varF=zeros(N,1);
for k=1:n
 tile=labkit.image.im2double(images{k});
 for d=1:4
  rgb=reshape(tile(round(.8*p):p,round(.73*p):round(1.27*p),:),[],3);
  e=4*k-4+d;F(e,:)=mean(rgb);varF(e)=mean(std(rgb));
  tile=rot90(tile);
 end
end
C=F./(.001+mean(F,2));
tol=max(.003,median(varF)*.4);
color=(max(0,sum(C.^2,2)+sum(C.^2,2)'-2*(C*C'))/3)./(tol^2+.02*(varF+varF').^2);
G=((mu+mu')/.009).^2+((features(:,1)-features(:,1)')/.005).^2+((features(:,2)-features(:,2)')/.009).^2;
D=log1p(G)+.85*log1p(color)+6*(sg==sg');
D(ceil((1:N)/4)'==ceil((1:N)/4))=inf;
end
