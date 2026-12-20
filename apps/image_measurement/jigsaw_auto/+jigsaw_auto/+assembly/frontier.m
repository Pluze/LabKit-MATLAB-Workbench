function [L,best]=frontier(D,flat,grid,width)
% Grow a rectangle from each possible corner using both exposed sides.
n=prod(grid);N=4*n;states=(1:N)';piece=ceil(states/4);
edge=states+mod(states-1+(0:3),4)-mod(states-1,4);
[~,b]=mink(flat,2*sum(grid));
boundary=false(N,1);boundary(b)=true;
pattern=boundary(edge)*[1;2;4;8];
pool=cell(16,1);
for t=0:15,pool{t+1}=find(pattern==t);end
best=inf;L=[];
D=D-.5*(min(D,[],2)+min(D));
for reverse=0:1
 [y,x]=ndgrid(1:grid(1),1:grid(2));
 [~,ord]=sort(max(y(:),x(:))*N+x(:)+y(:));
 if reverse,ord=reshape(grid(1)+1-y(ord)+(x(ord)-1)*grid(1),[],1);end
 cost=0;A=zeros(1,n,'uint16');used=false(1,n);
 for k=1:n
  cellID=ord(k);r=y(cellID);c=x(cellID);
  cand=pool{1+(r==1)+2*(c==grid(2))+4*(r==grid(1))+8*(c==1)};
  C=repmat(cost,1,numel(cand));
  if (~reverse && r>1)||(reverse && r<grid(1))
   C=C+D(edge(A(:,cellID+2*reverse-1),3-2*reverse),edge(cand,1+2*reverse));
  end
  if c>1,C=C+D(edge(A(:,cellID-grid(1)),2),edge(cand,4));end
  C(used(:,piece(cand)))=inf;
  [cost,u]=mink(C(:),min(width,numel(C)));
  valid=isfinite(cost);cost=cost(valid);u=u(valid);if isempty(u),return,end
  [parent,j]=ind2sub(size(C),u);s=cand(j);
  A=A(parent,:);A(:,cellID)=s;
  used=used(parent,:);used((1:numel(u))'+(piece(s)-1)*numel(u))=true;
 end
 if cost(1)<best,L=reshape(double(A(1,:)),grid);best=cost(1);end
end
end
