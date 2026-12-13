function parts=contactOverlap(shape,x,y,h)
% Signed integral y dx, split at all half-cell grid lines.
nx=2*numel(x); ny=2*numel(y);
v=(shape.Vertices-[x(1)-h/2 y(1)-h/2])/(h/2);
breaks=[0;find(isnan(v(:,1)));size(v,1)+1];
idx=(1:size(v,1))';
idx=idx(~isnan(v(:,1)));
next=(1:size(v,1))'+1;
next(breaks(2:end)-1)=breaks(1:end-1)+1;
a=v(idx,:); d=v(next(idx),:)-a;
% Orientation is determined from total signed area including holes.
sgn=sign(sum(d(:,1).*(a(:,2)+d(:,2)/2)));
cuts=cell(3,1);
cuts{1}=[(1:numel(idx))' zeros(numel(idx),1)];
for j=1:2
    lo=floor(min(a(:,j),a(:,j)+d(:,j)));
    count=max(0,ceil(max(a(:,j),a(:,j)+d(:,j)))-lo-1);
    k=repelem((1:numel(idx))',count);
    grid=lo(k)+(1:numel(k))'-repelem(cumsum(count)-count,count);
    cuts{j+1}=[k (grid-a(k,j))./d(k,j)];
end
cuts=sortrows(vertcat(cuts{:}));
k=cuts(:,1);
t=cuts(:,2);
u=[t(2:end);1];u([diff(k)>0;true])=1;
mid=a(k,:)+d(k,:).*((t+u)/2);
width=sgn*d(k,1).*(u-t);
col=max(1,min(nx,1+floor(mid(:,1))));
row=max(1,min(ny,1+floor(mid(:,2))));
z=mid(:,2)-(row-1);
partial=full(sparse(row,col,width.*z,ny,nx));
above=full(sparse(row,col,width,ny,nx));
w=partial+[flipud(cumsum(flipud(above(2:end,:)),1));zeros(1,nx)];
% Remove only roundoff slivers and reject inconsistent polygon integrals.
roundoff=1e-10;
areaTolerance=1e-8;
if any(w < -areaTolerance | w > 1+areaTolerance,"all")
    error("iontophoresis:Resolution","Contact area integration failed. Check the footprint and grid.");
end
w(w<roundoff)=0;
w(w>1-roundoff)=1;
expected=area(shape);
if abs(sum(w,"all")*(h/2)^2-expected)>areaTolerance*max(1,expected)
    error("iontophoresis:Resolution","Contact area disagrees with the footprint. Refine the grid.");
end
% One entry per occupied quadrant, in units of a quarter face.
[i,j,value]=find(w);
nodes=1+floor(i/2)+(ny/2+1)*floor(j/2);
faces=ceil(i/2)+ny/2*(ceil(j/2)-1);
parts=sparse(nodes,faces,value,(nx/2+1)*(ny/2+1),nx*ny/4);
end
