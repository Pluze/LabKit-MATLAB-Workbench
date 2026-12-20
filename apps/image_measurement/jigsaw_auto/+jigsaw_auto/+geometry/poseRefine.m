function L=poseRefine(L,base,arc,context,shape,f)
% Independent orientation-only optimization. Positions are retained.
% Input scores are normalized by robust finite medians before this call.
assert(all(L(:)>0),'Pose refinement requires a complete layout.');
[S,b,in]=jigsaw_auto.assembly.LayoutSearch.states(base,f,.5);
[Q,c,d]=jigsaw_auto.assembly.LayoutSearch.states(arc+context+.25*shape,f,.5);
[R,K]=size(L);N=numel(f);[y,x]=ndgrid(1:R,1:K);
border=[y(:)==1,x(:)==K,y(:)==R,x(:)==1];
B=double(border)*b'+double(~border)*in';D=double(border)*c'+double(~border)*d';
u=L(:,1:end-1);v=L(:,2:end);a=S{2}(sub2ind([N N],u(:),v(:)));
u=L(1:end-1,:);v=L(2:end,:);z=S{3}(sub2ind([N N],u(:),v(:)));cap=2*median([a(:);z(:)]);
initial=L;
for pass=1:3
 changed=false;
 for yy=1:R
  for xx=1:K
   best=L;E=energy(L,Q,D);
   for turn=0:3
    if turn==mod(L(yy,xx)-1,4),continue,end
    M=L;M(yy,xx)=4*floor((M(yy,xx)-1)/4)+turn+1;
    P=L;P(yy,xx)=initial(yy,xx);
    if energy(M,S,B)-energy(P,S,B)>cap,continue,end
    v=energy(M,Q,D);if v<E-1e-8,best=M;E=v;end
   end
   if ~isequal(best,L),L=best;changed=true;end
  end
 end
 if ~changed,break,end
end
 function E=energy(A,SS,BB)
  E=sum(BB(sub2ind(size(BB),(1:R*K)',A(:))));
  u=A(:,1:end-1);v=A(:,2:end);E=E+sum(SS{2}(sub2ind([N N],u(:),v(:))));
  u=A(1:end-1,:);v=A(2:end,:);E=E+sum(SS{3}(sub2ind([N N],u(:),v(:))));
 end
end
