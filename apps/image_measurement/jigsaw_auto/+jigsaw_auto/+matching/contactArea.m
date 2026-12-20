function v=contactArea(m,L)
% Internal seam-region missing/overlapping material percentages. This measures
% geometric occupancy, not correctness or reconstructed artwork accuracy.
[R,K]=size(L);A=zeros(R*100,K*100);
for y=1:R
 for x=1:K
 s=L(y,x);if s==0,continue,end
 b=rot90(m{ceil(s/4)},mod(s-1,4));[yy,xx]=find(b);yy=yy+100*(y-1)-40;xx=xx+100*(x-1)-40;ok=yy>=1&xx>=1&yy<=size(A,1)&xx<=size(A,2);p=sub2ind(size(A),yy(ok),xx(ok));A(p)=A(p)+1;
 end
end
[X,Y]=meshgrid(0:100*K-1,0:100*R-1);mask=(mod(X,100)<24|mod(X,100)>76|mod(Y,100)<24|mod(Y,100)>76)&X>24&X<100*K-24&Y>24&Y<100*R-24;
if ~any(mask(:)),v=[NaN NaN];else,v=100*[mean(A(mask)==0),mean(A(mask)>1)];end
end
