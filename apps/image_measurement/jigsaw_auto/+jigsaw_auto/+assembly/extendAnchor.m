function [pos,keep,angle]=extendAnchor(v,xy,rot,L,position,candidates)
% Each directed seam to an anchored neighbor proposes a rigid transform.
% Accept a unique plurality only if two contacts survive collision removal.
pos=[];keep=[];angle=0;grid=size(L);step=[-1 0;0 1;1 0;0 -1];
ed=reshape((4*(v-1)+(1:4))',[],1);
bank=candidates(ed,:);loc=position(ceil(bank/4));ix=find(loc>0);
if numel(ix)<2,return,end
b=bank(ix);old=loc(ix);a=ed(mod(ix-1,numel(ed))+1);
dir=mod(b-L(old),4);piece=ceil(a/4);
turn=mod(a-1-rot(piece)-dir-2,4);z=xy(piece,:);
for t=1:3
 active=turn>=t;z(active,:)=[-z(active,2) z(active,1)];
end
[yy,xx]=ind2sub(grid,old);dest=[yy xx]+step(dir+1,:);
ok=all(dest>=1 & dest<=grid,2);
ok(ok)=L(dest(ok,1)+(dest(ok,2)-1)*grid(1))==0;
if nnz(ok)<2,return,end
turn=turn(ok);piece=piece(ok);delta=dest(ok,:)-z(ok,:);
[proposals,~,index]=unique([turn delta],'rows');
votes=accumarray(index,1);[count,k]=max(votes);
if count<2 || nnz(votes==count)>1,return,end
angle=proposals(k,1);z=xy(v,:);
for t=1:angle,z=[-z(:,2) z(:,1)];end
z=z+proposals(k,2:3);
keep=all(z>=1 & z<=grid,2);
dst=z(:,1)+(z(:,2)-1)*grid(1);
keep(keep)=L(dst(keep))==0;
% Allow at most two displaced pieces per vote and one third of the group.
if nnz(~keep)>min(count*2,floor(numel(v)/3)),return,end
if nnz(ismember(piece(index==k),v(keep)))<2,return,end
pos=dst(keep);
end
