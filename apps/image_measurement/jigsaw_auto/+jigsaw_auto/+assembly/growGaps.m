function [L,position,added]=growGaps(L,position,c)
% Vote from occupied cells into adjacent holes. Resolve ties at both ends.
[h,w]=size(L);n=numel(L);added=0;
for pass=1:4
 t=find(L);[y,x]=ind2sub([h w],t);u=L(t);
 dst=t+[-1 h 1 -h];ok=[y>1 x<w y<h x>1];
 ix=find(ok);ix=ix(~L(dst(ix)));
 if isempty(ix),return,end
 d=floor((ix-1)/numel(t));a=u(mod(ix-1,numel(t))+1);a=a-mod(a-1,4)+mod(a-1+d,4);
 % Each neighboring cell gets one vote per candidate, even with ties.
 b=sort(c(a,:),2);first=[true(numel(a),1) diff(b,1,2)~=0];
 state=b-mod(b-1,4)+mod(b-1-d-2,4);
 cellId=repmat(dst(ix),size(c,2),1);state=state(:);
 free=first(:) & position(ceil(state/4))==0;
 if ~any(free),return,end
 [pairs,~,k]=unique([cellId(free) state(free)],'rows');
 votes=accumarray(k,1);s=find(votes>=2);
 if isempty(s),return,end
 i=pairs(s,1);u=pairs(s,2);j=ceil(u/4);v=votes(s);
 best=accumarray(i,v,[n 1],@max);pick=best(i)==v;
 ties=accumarray(i,double(pick),[n 1]);pick=pick & ties(i)==1;
 best=accumarray(j,v,[n 1],@max);ok=best(j)==v;
 ties=accumarray(j,double(ok),[n 1]);pick=pick & ok & ties(j)==1;
 if ~any(pick),return,end
 L(i(pick))=u(pick);position(j(pick))=i(pick);added=added+nnz(pick);
end
end
