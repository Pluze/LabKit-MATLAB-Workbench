function [L,info]=orientLayout(L,info)
% A partial scan may rotate the whole solution but cannot move individual pieces.
if ~strcmp(info.status,'partial'),return,end
A=info.anchors;best=0;choice=L;
for k=0:3
 B=rot90(L,k);if ~isequal(size(A),size(B)),continue,end
 z=B>0;B(z)=B(z)+mod(B(z)-1+k,4)-mod(B(z)-1,4);
 votes=nnz(z & B==A);
 if votes>best,best=votes;choice=B;info.turn=k;end
end
if best>=max(2,ceil(.6*nnz(A)))
 L=choice;info.message=sprintf('Blind layout + reference orientation (%d agreeing pieces)',best);
else
 info.turn=0;info.status='fallback';info.message='Blind fallback: inconsistent reference anchors';
end
end
