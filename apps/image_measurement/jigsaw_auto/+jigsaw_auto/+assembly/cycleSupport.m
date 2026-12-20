function C=cycleSupport(C,f,t)
% Four-piece loop support; only distinct physical entity states.
N=numel(f);id=ceil((1:N)'/4);r=mod((0:N-1)',4);
good=t*t'<0&isfinite(C);D=C;D(~good)=inf;[~,ord]=sort(D,2);rank=zeros(N);
for i=1:N,rank(i,ord(i,:))=1:N;end
D=D/median(D(isfinite(D)))+.33*(log(1+rank)+log(1+rank'));D(~good)=1e3;
S=cell(4,1);for g=0:3,a=4*(id-1)+mod(r+g,4)+1;b=4*(id-1)+mod(r+g+2,4)+1;S{g+1}=D(a,b);end
A=4*(id-1)+mod(r+1,4)+1;B=4*(id-1)+mod(r+3,4)+1;
Q=zeros(N);
for g=[1 3]
 M=S{g};[val,ix]=mink(M,min(14,N),2);base=val(:,1);fl=f(4*(id-1)+mod(r+g-1,4)+1)<4.5;
 for a=1:N
  for b=1:N
   if id(a)==id(b),continue,end
   if fl(a)&&fl(b),v=0;elseif xor(fl(a),fl(b)),v=5;else
    x=ix(a,:);y=ix(b,:);z=val(a,:)'+val(b,:)+S{2}(x,y);
    xx=reshape(id(x),[],1);yy=reshape(id(y),1,[]);ok=xx~=yy&xx~=id(b)&yy~=id(a);z(~ok)=1000;
    v=min(z(:))-base(a)-base(b);
   end
   Q(a,b)=Q(a,b)+v/2;
  end
 end
end
C=zeros(N);C(A,B)=Q;C=(C+C')/2;C=max(0,min(10,C));
end
