function [L,best]=blockRefine(L,C,f,rel)
% Exhaustive rigid-region exchange and quarter-turn repair.
% Complete rectangular candidate only. Maintains identity and preserves
% internal contacts of a connected block. Uses no reference information.
if nargin<4,rel=.5;end
assert(all(L(:)>0),'Block refinement requires a full layout.');
[R,K]=size(L);N=numel(f);[S,B]=jigsaw_auto.assembly.layoutModel(L,C,f,rel);
best=energy(L);
for pass=1:5
 changed=false;
 for h=1:R
  for w=1:K
   if h*w>R*K/2,continue,end
   if h==w,turns=0:3;else,turns=[0 2];end
   for y0=1:R-h+1
    for x0=1:K-w+1
     for y1=y0:R-h+1
      for x1=1:K-w+1
       if ~(y0+h<=y1||x0+w<=x1||x1+w<=x0),continue,end
       if y0==y1&&x1<=x0,continue,end
       a=L(y0:y0+h-1,x0:x0+w-1);d=L(y1:y1+h-1,x1:x1+w-1);
       for k=turns
        V=L;aa=rot90(a,k);dd=rot90(d,-k);
        V(y1:y1+h-1,x1:x1+w-1)=4*floor((aa-1)/4)+mod(aa-1+k,4)+1;
        V(y0:y0+h-1,x0:x0+w-1)=4*floor((dd-1)/4)+mod(dd-1-k,4)+1;
        E=energy(V);
        if E<best-1e-8,L=V;best=E;changed=true;end
       end
      end
     end
    end
   end
  end
 end
 if ~changed,break,end
end
 function E=energy(A)
  E=sum(B(sub2ind(size(B),(1:R*K)',A(:))));
  u=A(:,1:end-1);v=A(:,2:end);E=E+sum(S{2}(sub2ind([N N],u(:),v(:))));
  u=A(1:end-1,:);v=A(2:end,:);E=E+sum(S{3}(sub2ind([N N],u(:),v(:))));
 end
end
