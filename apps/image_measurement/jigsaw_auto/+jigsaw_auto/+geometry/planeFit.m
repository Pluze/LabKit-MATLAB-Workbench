function field=planeFit(centers,T,scale,err)
% Fit the rotation-invariant local metric over the common support plane.
n=numel(scale);xy=centers(:,1:2);xy=(xy-mean(xy))./max(1,std(xy));
X=[ones(n,1),xy];B=zeros(n,3);R=zeros(2,2,n);
for j=1:n
 A=T(:,:,j)*scale(j);
 [u,s,v]=svd(A);R(:,:,j)=u*v';M=u*s*u';
 B(j,:)=M([1 2 4]);
end
prior=1./(1+err(:)/max(.01,median(err)));
w=prior;
for pass=1:5
 P=X*((X'*(w.*X)+1e-6*eye(3))\(X'*(w.*B)));
 e=sqrt(sum((P-B).^2,2));
 w=prior./(1+(e/max(.01,median(e))).^2);
end
field=T;
for j=1:n
 v=P(j,:);A=[v(1) v(2);v(2) v(3)];
 if min(eig(A))>.5 && max(eig(A))<1.6,field(:,:,j)=A*R(:,:,j)/scale(j);end
end
end
