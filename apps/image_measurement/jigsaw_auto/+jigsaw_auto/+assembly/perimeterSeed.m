function [p,m,seed,options]=perimeterSeed(p,m,A,B,h,grid)
% Orient the two sides incident to a corner as the top and left borders.
% Bound the dense border problem by a constant multiple of piece count.
options=cell(1,4);seed=[];n=numel(h)/4;count=2*sum(grid);
if min(grid)<3 || prod(grid)~=n || count^2>32*n,return,end
e=(1:numel(h))';next=@(a,k)4*floor((a-1)/4)+mod(a-1+k,4)+1;
[low,chosen]=mink(h,count);
if low(end)*3>=median(h),return,end
flat=false(size(h));flat(chosen)=true;
corner=find(flat & flat(next(e,1)));
if numel(corner)~=4 || numel(unique(ceil(corner/4)))~=4,return,end
% Select one outside edge per remaining border piece.
f=reshape(h,4,n);f(:,ceil(corner/4))=inf;
[score,d]=min(f,[],1);[~,t]=mink(score,count-8);r=reshape(4*(t-1)+d(t),[],1);
x=next([next(corner,1);r],1);y=next([corner;r],-1);
% Compare clockwise successors with counterclockwise predecessors.
D=zeros(numel(x),numel(x));w=size(A,2)/4;cols=reshape(1:4*w,w,4);cols=cols(2:end-1,:);
U=A(x,cols(:));V=B(y,cols(:));
for j=1:numel(x),D(:,j)=sum(abs(U-V(j,:)),2);end
D(ceil(x/4)==ceil(y'/4))=inf;D(1:4,1:4)=inf;
R=D./max(eps,min(D,[],2));C=D./max(eps,min(D,[],1));
W=exp(-5*(R+C-2));
for i=1:6
 W=W./(.05+sum(W,2));W=W./(.05+sum(W,1));
end
[a,u]=maxk(W,2,2);[b,v]=maxk(W,2,1);
u=u(:,1);q=find(v(1,u)'==(1:length(x))');
strength=min(1-a(q,2)./a(q,1),1-(b(2,u(q))./b(1,u(q)))');
q=q(strength>=.5);t=u(q);pair=[x(q);y(t)];
if 2*numel(q)<numel(x),return,end
links=zeros(numel(x),1);links(q)=t;back=links*0;back(t)=q;
for root=1:4
 right=chain(links,root,grid(2)-1);
 down=chain(back,root,grid(1)-1);
 if numel(right)+numel(down)-1<3,continue,end
 % The first flat edge of a top-left corner points left, the next points up.
 state=[next(corner(root),1);r(right(2:end)-4);next(r(down(2:end)-4),1)];
 dst=[1;1+grid(1)*(1:numel(right)-1)';(2:numel(down))'];
 if numel(unique(ceil(state/4)))~=numel(state),continue,end
 options{root}=[state dst];
 if numel(state)>size(seed,1),seed=options{root};end
end
if isempty(seed),seed=[];return,end
p(pair)=[y(t);x(q)];m(pair)=2;
m([corner;next(corner,1);r])=-1;
end

function path=chain(links,root,limit)
path=zeros(1,max(1,limit));
path(1)=root;
for k=2:limit
    next=links(path(k-1));
    if next<=4 || any(path(1:k-1)==next)
        path=path(1:k-1);
        return
    end
    path(k)=next;
end
end
