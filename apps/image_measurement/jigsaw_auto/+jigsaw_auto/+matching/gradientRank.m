function [idx,cost]=gradientRank(A,B,idx,cost)
% Compare tangential RGB changes on interior samples of oriented seams.
% Normalize by the alternatives for each query to retain the cost scale.
N=size(A,1);p=size(A,2)/4;
cols=reshape(1:3*p,p,3);cols=cols(2:end-1,:);
G=zeros(size(idx));a=A(:,cols(:));b=B(:,cols(:));
for k=1:size(idx,2)
 r=a-b(idx(:,k),:);
 G(:,k)=sum(abs(diff(reshape(r,N,[],3),1,2)),[2 3]);
end
D=cost+G./max(eps,median(G,2))/5;
[D,order]=sort(D,2);
idx=idx((1:N)'+N*(order-1));
cost=1+(D-D(:,1));
end
