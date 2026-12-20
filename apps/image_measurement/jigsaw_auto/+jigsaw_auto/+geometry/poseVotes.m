function [label,xy,rot,joins]=poseVotes(label,xy,rot,candidates,cost,margin,shapes)
% Vote for rigid transforms between components, using independent seam pairs.
n=numel(label);step=[-1 0;0 1;1 0;0 -1];joins=0;
N=4*n;idx=(1:N)';
W=exp(-2*max(0,cost./max(cost(:,1),eps)-1));
W(~isfinite(cost))=0;
G=sparse(repmat(idx,size(candidates,2),1),candidates(:),W(:),N,N);
[a,b,w]=find(triu(sqrt(G.*G'),1));
valid=w>.02 & margin(a)>=0 & margin(b)>=0;
a=a(valid);b=b(valid);w=w(valid);
for pass=1:6
 i=ceil(a/4);j=ceil(b/4);different=label(i)~=label(j);
 a=a(different);b=b(different);w=w(different);
 if isempty(a),break,end
 i=ceil(a/4);j=ceil(b/4);flip=label(i)>label(j);
 x=a(flip);a(flip)=b(flip);b(flip)=x;
 i=ceil(a/4);j=ceil(b/4);
 d=mod(a-1-rot(i),4);r=mod(b-1-rot(j)-d-2,4);
 z=xy(j,:);
 for t=1:3
  k=r>=t;z(k,:)=[-z(k,2) z(k,1)];
 end
 offset=xy(i,:)+step(d+1,:)-z;
 [keys,~,ix]=unique([label(i) label(j) r offset],'rows');
 votes=accumarray(ix,w);counts=accumarray(ix,1);
 good=find(counts>=2 & votes>=.5);
 if isempty(good),break,end
 [~,order]=sort(votes(good),'descend');
 used=false(n,1);before=joins;
 members=accumarray(label,(1:n)',[n 1],@(q){q},{[]});
 for t=good(order)'
  u=keys(t,1);v=keys(t,2);
  if used(u)||used(v),continue,end
  p=members{u};q=members{v};z=xy(q,:);
  for k=1:keys(t,3),z=[-z(:,2) z(:,1)];end
  z=z+keys(t,4:5);allxy=[xy(p,:);z];
  span=sort(max(allxy)-min(allxy)+1);
  if ~any(all(shapes>=span,2)),continue,end
  hash=allxy(:,1)+(4*n+1)*allxy(:,2);
  if numel(unique(hash))<numel(hash),continue,end
  label(q)=u;xy(q,:)=z;rot(q)=mod(rot(q)+keys(t,3),4);
  used([u v])=true;joins=joins+1;
 end
 if before==joins,break,end
end
end
