function [cells,keep,on]=cornerAnchor(v,z,r,grid,profile,partner)
% Infer each translation from adjacent flat edges joined by a mutual seam.
% Directions and input rotations use zero-based counterclockwise turns.
cells=[];keep=[];on=[];
if any(max(z)-min(z)>=grid),return,end
if islogical(profile)
 on=profile;
else
 count=2*sum(grid);
 if count>=numel(profile),return,end
 [values,flat]=mink(profile,count);
 if values(end)>=median(profile),return,end
 on=false(size(profile));on(flat)=true;
end
z=z-min(z)+1;
offset=zeros(1,2);witness=cell(1,2);
for axis=1:2
 shifts=cell(2,1);pairs=cell(2,1);
 for d=axis-1:2:3
  edge=4*(v-1)+mod(r+d,4)+1;
  q=find(on(edge));
  if numel(q)<2,continue,end
  [~,order]=sortrows(z(q,:),[axis 3-axis]);q=q(order);
  a=q(1:end-1);b=q(2:end);
  u=4*(v(a)-1)+mod(r(a)+axis,4)+1;
  w=4*(v(b)-1)+mod(r(b)+axis+2,4)+1;
  valid=z(a,axis)==z(b,axis) & z(b,3-axis)==z(a,3-axis)+1 & partner(u)==w & partner(w)==u;
  target=1+(grid(axis)-1)*(d==1||d==2);
  shifts{1+floor(d/2)}=target-z(a(valid),axis);
  pairs{1+floor(d/2)}=[a(valid) b(valid)];
 end
 shifts=vertcat(shifts{:});pairs=vertcat(pairs{:});
 if isempty(shifts),return,end
 [keys,~,ix]=unique(shifts);
 % Reject impossible translations before resolving a tie.
 votes=accumarray(ix,1);
 for j=1:numel(keys)
  pos=z(:,axis)+keys(j);
  if nnz(pos<1 | pos>grid(axis))>sqrt(numel(v)),votes(j)=0;end
 end
 [support,k]=max(votes);
 if support==0,return,end
 witness{axis}=pairs(ix==k,:);
 if nnz(votes==support)>1,return,end
 offset(axis)=keys(k);
end
z=z+offset;keep=all(z>=1 & z<=grid,2);
% Reject translations that would discard more than a boundary-sized fringe.
if nnz(~keep)>sqrt(numel(v)),return,end
% The border pairs must survive trimming on the other axis.
for axis=1:2
 q=witness{axis};
 if ~any(keep(q(:,1)) & keep(q(:,2))),return,end
end
cells=z(keep,1)+grid(1)*(z(keep,2)-1);
end
