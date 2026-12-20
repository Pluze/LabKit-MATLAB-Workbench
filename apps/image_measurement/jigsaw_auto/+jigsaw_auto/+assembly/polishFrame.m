function L=polishFrame(L,D,flat)
% Beam normalization discounts difficult edges. Restore absolute costs
% here because exchanges can change which edges face the perimeter.
n=numel(L);N=4*n;idx=(1:N)';
turn=@(d)idx+mod(idx-1+d,4)-mod(idx-1,4);
% Reassign independent checkerboard cells jointly to release wrong cycles.
for sweep=1:8
 old=L;
 for parity=0:1
  [y,x]=ndgrid(1:size(L,1),1:size(L,2));
  cells=find(mod(x+y,2)==parity);pieces=ceil(L(cells)/4);
  cost=zeros(numel(cells),N);
  for r=1:4
   neighbor=circshift(L,[1 0]);
   switch r
    case 1,inside=y>1;
    case 2,inside=x<size(L,2);neighbor=circshift(L,[0 -1]);
    case 3,inside=y<size(L,1);neighbor=circshift(L,[-1 0]);
    case 4,inside=x>1;neighbor=circshift(L,[0 1]);
   end
   t=turn(r-1);opp=turn(mod(r+1,4));valid=inside(cells);
   cost(valid,:)=cost(valid,:)+D(opp(neighbor(cells(valid))),t);
   cost(~valid,:)=cost(~valid,:)+flat(t)';
  end
  [C,r]=min(reshape(cost',4,n,[]),[],1);C=reshape(C,n,[]);r=reshape(r,n,[]);
  pairs=jigsaw_auto.assembly.assignRows(C(pieces,:));
  u=pieces(pairs(:,1));v=pairs(:,2);
  L(cells(v))=4*(u-1)+r(sub2ind(size(r),u,v));
 end
 % Check exchanges across both parities, including adjacent pairs.
 [a,b]=find(triu(true(n),1));
 a=repmat(a,16,1);b=repmat(b,16,1);
 v=0:15;v=repelem(v,numel(a)/16)';
 sa=4*floor((L(b)-1)/4)+mod(v,4)+1;
 sb=4*floor((L(a)-1)/4)+floor(v/4)+1;
 gain=zeros(size(v));
 for side=1:4
  t=turn(side-1);opp=turn(mod(side+1,4));
  dir=[1 0;0 -1;-1 0;0 1];
  near=circshift(reshape(1:n,size(L)),dir(side,:));
  switch side
   case 1,near(1,:)=0;
   case 2,near(:,end)=0;
   case 3,near(end,:)=0;
   case 4,near(:,1)=0;
  end
  for pair=1:2
   if pair==1,u=a;z=b;new=sa;other=sb;else,u=b;z=a;new=sb;other=sa;end
   ext=near(u)==0;
   gain(ext)=gain(ext)+flat(t(new(ext)))-flat(t(L(u(ext))));
   ok=~ext & (pair==1 | near(u)~=z);
   before=L(near(u(ok)));after=before;shared=near(u(ok))==z(ok);
   vv=other(ok);after(shared)=vv(shared);
   gain(ok)=gain(ok)+D(t(new(ok))+N*(opp(after)-1))-D(t(L(u(ok)))+N*(opp(before)-1));
  end
 end
 [delta,k]=min(gain);
 if delta< -1e-7,L(a(k))=sa(k);L(b(k))=sb(k);end
 if isequal(L,old),break,end
end
end
