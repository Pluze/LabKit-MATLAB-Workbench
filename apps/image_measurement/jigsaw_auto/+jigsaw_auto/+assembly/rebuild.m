function L=rebuild(L,D,flat,width)
% Reopen a band along each side, preserving the complementary interior.
n=numel(L);N=4*n;idx=(1:N)';piece=ceil(idx/4);
edge=idx+mod(idx-1+(0:3),4)-mod(idx-1,4);
[~,b]=mink(flat,2*sum(size(L)));
mask=false(N,1);mask(b)=true;
code=mask(edge)*[1;2;4;8];
D=D-.5*(min(D,[],2)+min(D));
for depth=ceil(min(size(L))*[.38 .22])
 for rot=1:4
  L=rot90(L);L=4*floor((L-1)/4)+mod(L,4)+1;
  [~,w]=size(L);m=depth*w;
  allowed=false(n,1);allowed(piece(L(1:depth,:)))=true;
  if nnz(code==3 & allowed(piece))~=2,continue,end
  pool=cell(16,1);
  for t=[0 1 2 3 8 9],pool{t+1}=find(code==t & allowed(piece));end
  strip=L(depth:-1:1,:);anchor=L(depth+1,:);
  cost=0;A=zeros(1,m,'uint16');used=false(1,n);
  for k=1:m
   [r,c]=ind2sub([depth w],k);
   cand=pool{1+(r==depth)+2*(c==w)+8*(c==1)};
   if r==1,bottom=anchor(c);else,bottom=A(:,k-1);end
   C=cost+D(edge(bottom,1),edge(cand,3));
   if c>1,C=C+D(edge(A(:,k-depth),2),edge(cand,4));end
   C(used(:,piece(cand)))=inf;
   [cost,u]=mink(C(:),min(width,numel(C)));
   valid=isfinite(cost);cost=cost(valid);u=u(valid);if isempty(u),break,end
   [parent,j]=ind2sub(size(C),u);s=cand(j);
   A=A(parent,:);A(:,k)=s;
   used=used(parent,:);used((1:numel(u))'+(piece(s)-1)*numel(u))=true;
  end
  if isempty(cost),continue,end
  bottom=[anchor;strip(1:end-1,:)];
  old=sum(D(sub2ind(size(D),edge(bottom(:),1),edge(strip(:),3))));
  v=strip(:,1:end-1);u=strip(:,2:end);
  old=old+sum(D(sub2ind(size(D),edge(v(:),2),edge(u(:),4))));
  if cost(1)<old,L(depth:-1:1,:)=reshape(double(A(1,:)),depth,w);end
 end
end
end
