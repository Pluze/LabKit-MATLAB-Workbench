function L=reassign(L,C,f)
[S,B]=jigsaw_auto.assembly.layoutModel(L,C,f,.5);
[R,K]=size(L);[y,x]=ndgrid(1:R,1:K);
neighbors=[(1:numel(L))'-1 (1:numel(L))'+R (1:numel(L))'+1 (1:numel(L))'-R];
neighbors([y(:)==1 x(:)==K y(:)==R x(:)==1])=0;
for pass=1:6
 old=L;
 for parity=0:1
  pos=find(mod(x+y,2)==parity);n=numel(pos);
  states=reshape((4*floor((L(pos)-1)/4)+(1:4))',1,[]);
  cost=B(pos,states);
  for g=1:4
   other=neighbors(pos,g);keep=other>0;
   cost(keep,:)=cost(keep,:)+S{g}(states,L(other(keep)))';
  end
  [A,turn]=min(reshape(cost,n,4,n),[],2);A=reshape(A,n,n);
  pairs=jigsaw_auto.assembly.assignRows(A);idx=sub2ind([n n],pairs(:,1),pairs(:,2));
  next=states(4*(pairs(:,2)-1)+turn(idx));
  cur=sub2ind(size(cost),(1:n)',4*(0:n-1)'+mod(L(pos)-1,4)+1);
  if sum(A(idx))<sum(cost(cur))-1e-8,L(pos(pairs(:,1)))=next;end
 end
 if isequal(old,L),break,end
end
end
