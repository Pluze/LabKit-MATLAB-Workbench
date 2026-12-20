function [features,flat,kind]=cutFeatures(masks)
% Signed material profile. Integrating occupancy counts undercuts, unlike
% sampling only the first occupied pixel in each column.
n=numel(masks);features=zeros(4*n,65);flat=zeros(4*n,1);kind=flat;
for k=1:n
 m=masks{k};
 for r=1:4
  e=4*(k-1)+r;
  y=sum(m(10:72,59:123),1)-32;
  shoulder=[1:10 56:65];x=1:65;
  slope=(median(y(56:65))-median(y(1:10)))/55;
  y=y-slope*(x-33);y=y-median(y(shoulder));
  features(e,:)=y;flat(e)=sqrt(mean(y(13:53).^2));
  kind(e)=sign(sum(y(13:53)));
  m=rot90(m);
 end
end
end
