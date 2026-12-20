function L=growSquare(L,D,partner,periodic)
% Seed a periodic board with its strongest connected component, then grow
% a frontier by adding mutually distinctive contacts in confidence order.
n=numel(L);ids=reshape(1:n,size(L));links=cell(1,2);
for d=0:1
 u=L(2:end,:);v=L(1:end-1,:);
 a=side(u(:),d);b=side(v(:),d+2);
 good=partner(a)==b & partner(b)==a;
 i=ids(2:end,:);j=ids(1:end-1,:);
 i=i(:);j=j(:);links{d+1}=[i(good) j(good)];
 L=rot90(L);ids=rot90(ids);
end
links=vertcat(links{:});
L=rot90(L,2);ids=rot90(ids,2);
label=conncomp(graph(links(:,1),links(:,2),[],n));
keep=label==mode(label);
if nnz(keep)==n || nnz(keep)<4,return,end
L(~keep)=0;placed=nnz(keep);
delta=[-1 0;0 1;1 0;0 -1];
neighbors=zeros(n,4);
for d=1:4
 s=circshift(ids,-delta(d,:));
 if ~periodic
  if d==1,s(1,:)=n+1;elseif d==2,s(:,end)=n+1;
  elseif d==3,s(end,:)=n+1;else,s(:,1)=n+1;end
 end
 neighbors(:,d)=s(:);
end
used=false(n,1);used(ceil(L(L>0)/4))=true;
while placed<n
 holes=find(~L);slots=[L(:);0];nbr=reshape(slots(neighbors(holes,:)),[],4);
 degree=sum(nbr>0,2);front=find(degree>0);
 states=4*(find(~used)-1)+(1:4);h=size(states,1);states=states(:);
 C=zeros(numel(front),4*h);
 for d=0:3
  edge=nbr(front,d+1);ok=edge>0;
  if ~any(ok),continue,end
  q=side(edge(ok),d+2);p=side(states,d);
  C(ok,:)=C(ok,:)+min(4,D(q,p));
 end
 [v,j]=mink(C,2,2);
 priority=(v(:,2)-v(:,1))+.35*degree(front)-v(:,1)./degree(front);
 [~,best]=max(priority);
 s=states(j(best,1));L(holes(front(best)))=s;
 used(ceil(s/4))=true;placed=placed+1;
end
end
function a=side(v,d)
a=v-mod(v-1,4)+mod(v-1+d,4);
end
