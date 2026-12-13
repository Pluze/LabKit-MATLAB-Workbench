function [r,u,anodeSource]=tetraConduction(m,pads,sigma,h,dz,targetMA,maxVoltage,parts,contactId,withDrugSource)
% Each surface vertex represents the adjacent quarter faces.
pad=zeros(size(contactId)+1);
for k=1:numel(pads)
    in=full(sum(parts(:,contactId(:)==k),2))>0;
    if ~any(in) || any(pad(in))
        error("iontophoresis:Resolution","Refine the grid to separate terminal contact patches.");
    end
    pad(in)=k;
end
capacity=conv2(ones(size(contactId)),ones(2),'full');
frac=reshape(full(sum(parts,2)),size(pad))./capacity;
active=find(pad);
fixed=find(frac==1);
partial=find(frac>0 & frac<1);
anodes=find(string({pads.role})=="ANODE");
u=zeros(m.n,1);
u(fixed)=ismember(pad(fixed),anodes);
free=true(m.n,1); free(fixed)=false;
a=m.left; b=m.right; g=sigma*m.g;
K=sparse([a;b;a;b],[a;b;b;a],[g;g;-g;-g],m.n,m.n);
% Average the fixed-potential and insulated nodal equations.
D=full(diag(K));
% Symmetric scaling by the free area keeps nearly fixed rows bounded.
w=ones(m.n,1);
w(partial)=sqrt(1-frac(partial));
S=spdiags(w,0,m.n,m.n);
B=S*K*S+sparse(partial,partial,D(partial).*frac(partial),m.n,m.n);
% Solve for the correction from the terminal potential at partial nodes.
u(partial)=ismember(pad(partial),anodes);
rhs=-w(free).*(K(free,:)*u);
A=B(free,free);
L=ichol(A,struct('type','ict','droptol',1e-3));
[v,flag]=pcg(A,rhs,1e-10,1500,L,L');
if flag~=0, error("iontophoresis:Convergence","Tetrahedral potential solve did not converge."); end
u(free)=u(free)+w(free).*v;
reaction=K(active,:)*u;
branch=accumarray(pad(active),reaction,[numel(pads) 1]);
net=sum(branch(anodes));
if net<=0 || abs(sum(branch))>1e-6*net
    error("iontophoresis:Convergence","Tetrahedral terminal currents failed the conservation check.");
end
required=targetMA*1e-3/net;
voltage=min(required,maxVoltage);
u=u*voltage;
% Distribute each pad's nodal reaction over its own contacted face areas.
anodeSource=[];
scale=zeros(numel(pad),1);
scale(active)=reaction*voltage./full(sum(parts(active,:),2));
flow=spdiags(scale,0,numel(pad),numel(pad))*parts;
normal=reshape(full(sum(flow,1)),size(contactId))/h^2;
if withDrugSource
    anodeSource=spfun(@(v) max(0,v),flow);
    anodeSource(:,~ismember(contactId(:),anodes))=0;
end
r=struct("voltage",voltage,"requiredVoltage",required,"limited",required>maxVoltage, ...
    "resistanceOhm",1/net,"padMA",branch*voltage*1e3,"normal",normal);
corners=u(m.base+m.offset');
r.potential=reshape(corners*m.weights',m.size);
orders=perms(1:3);
lengths=[h h dz];
field=zeros(size(m.base));
% Each diagonal starts at one of the four lower-index face vertices.
% Flip each coordinate once to trace the six paths to its opposite corner.
for start=0:3
    for t=1:6
        k=start+1;
        squared=zeros(size(field));
        for dim=orders(t,:)
            next=1+bitxor(k-1,2^(dim-1));
            squared=squared+((corners(:,next)-corners(:,k))/lengths(dim)).^2;
            k=next;
        end
        field=field+sqrt(squared)/24;
    end
end
r.field=reshape(field,m.size);
end
