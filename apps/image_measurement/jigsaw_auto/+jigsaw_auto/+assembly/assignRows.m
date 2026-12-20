function pairs=assignRows(A)
% Rectangular minimum-cost assignment, shortest augmenting path Hungarian.
% Returns [row,column], one-to-one, without Optimization Toolbox.
transposed=size(A,1)>size(A,2);if transposed,A=A';end
[n,m]=size(A);A(~isfinite(A))=1e5;u=zeros(n,1);v=zeros(m+1,1);p=zeros(m+1,1);way=p;
for i=1:n
 p(1)=i;j0=1;minv=inf(m+1,1);used=false(m+1,1);
 while true
  used(j0)=true;i0=p(j0);delta=inf;j1=0;
  for j=2:m+1
   if used(j),continue;end
   cur=A(i0,j-1)-u(i0)-v(j);
   if cur<minv(j),minv(j)=cur;way(j)=j0;end
   if minv(j)<delta,delta=minv(j);j1=j;end
  end
  for j=1:m+1
   if used(j),u(p(j))=u(p(j))+delta;v(j)=v(j)-delta;else,minv(j)=minv(j)-delta;end
  end
  j0=j1;if p(j0)==0,break;end
 end
 while true
  j1=way(j0);p(j0)=p(j1);j0=j1;if j0==1,break;end
 end
end
cols=find(p(2:end)>0);pairs=[p(cols+1),cols(:)];if transposed,pairs=fliplr(pairs);end
end
