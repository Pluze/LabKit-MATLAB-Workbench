function [L,shift]=frameLayout(L,profile,partner)
% Locate the outside cuts on a cyclic grid. Preserve reciprocal seams.
shift=zeros(1,2);
profile=profile(:);partner=partner(:);
for d=0:1
 bottom=4*floor((L-1)/4)+mod(L-1+d+2,4)+1;
 top=circshift(4*floor((L-1)/4)+mod(L-1+d,4)+1,-1,1);
 valid=L>0 & circshift(L,-1,1)>0;
 a=bottom(valid);b=top(valid);a=a(:);b=b(:);
 score=zeros(size(L));
 score(valid)=double(partner(a)==b & partner(b)==a) ...
   +min(1,(profile(a)+profile(b))/max(eps,2*median(profile)));
 loss=sum(score,2);[best,k]=min(loss);
 if best+1<loss(end)
  L=circshift(L,-k,1);shift(d+1)=k;
 end
 L=rot90(L);
end
L=rot90(L,2);
end
