function L=searchFrame(D,flat,grid,width)
n=prod(grid);N=n*4;idx=(1:N)';id=ceil(idx/4);
turn=@(d)idx+mod(idx-1+d,4)-mod(idx-1,4);
D=D-.5*(min(D,[],2)+min(D));
L=[];best=inf;
for direction=1:4
 cost=0;states=zeros(1,n);used=false(1,n);
 for k=1:n
  [y,x]=ind2sub(grid,k);
  reverse=direction>2;
  if reverse,y=grid(1)+1-y;end
  border=[y==1 x==grid(2) y==grid(1) x==1];
  penalty=zeros(N,1);
  for r=find(border),penalty=penalty+flat(turn(r-1));end
  C=cost+penalty';
  if mod(k-1,grid(1))>0
   t=turn(2-2*reverse);C=C+D(t(states(:,k-1)),turn(2*reverse));
  end
  if x>1,t=turn(1);C=C+D(t(states(:,k-grid(1))),turn(3));end
  C(used(:,id))=inf;
  [cost,u]=mink(C(:),min(width,nnz(isfinite(C))));
  if isempty(u),break,end
  [parent,state]=ind2sub(size(C),u);
  states=states(parent,:);states(:,k)=state;
  used=used(parent,:);used((1:numel(u))'+(id(state)-1)*numel(u))=true;
 end
 if ~isempty(cost) && cost(1)<best
  L=reshape(states(1,:),grid);if reverse,L=flipud(L);end;best=cost(1);
 end
 grid=fliplr(grid);
 end
end
