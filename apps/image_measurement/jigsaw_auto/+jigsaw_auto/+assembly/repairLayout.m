function [L,changed]=repairLayout(L,A,B,partner,border)
if nargin<5,border=[];end
% Reassign unsupported group members on independent checkerboard cells.
% No two released cells share a seam, so the assignment cost is additive.
changed=0;[y,x]=ndgrid(1:size(L,1),1:size(L,2));
for pass=1:2
 before=L;
 for parity=[0 1 2]
  bad=zeros(size(L));degree=bad;
  for d=0:3
   delta=[-1 0;0 1;1 0;0 -1];q=delta(d+1,:);
   inside=y+q(1)>0 & y+q(1)<=size(L,1) & x+q(2)>0 & x+q(2)<=size(L,2);
   a=side(L,d);b=side(circshift(L,-q),d+2);
   bad=bad+double(inside & reshape(partner(a),size(L))~=b & reshape(partner(b),size(L))~=a);
   degree=degree+inside;
  end
  if parity==2
   % Across both parities a misplaced edge chain can move as a unit.
   % Recheck the complete seam energy because released cells may touch.
   holes=find(bad>=max(2,degree-1));
  else
   holes=find(mod(y+x,2)==parity & bad>=max(2,degree-1));
  end
  if isempty(holes),continue,end
  [~,order]=maxk(bad(holes),min(64,numel(holes)));holes=holes(order);
  proposal=L;proposal(holes)=0;
  proposal=jigsaw_auto.assembly.fillLayout(proposal,A,B,border);
  if parity==2 && (~any(proposal(:)~=L(:)) || ...
    energy(proposal,holes,A,B,border)>=energy(L,holes,A,B,border)),continue,end
  changed=changed+nnz(proposal~=L);L=proposal;
 end
 if isequal(before,L),break,end
end
end
function e=side(s,d)
e=4*floor((s-1)/4)+mod(s-1+d,4)+1;
end

function value=energy(L,holes,A,B,border)
active=false(size(L));active(holes)=true;
value=0;
for d=0:3
 a=side(L,d);
 if ~isempty(border),value=value+nnz(~border(a(1,:)));end
 b=side(L,mod(d+2,4));
 touch=active(1:end-1,:)|active(2:end,:);
 u=a(2:end,:);v=b(1:end-1,:);
 value=value+.5*sum((A(u(touch),:)-B(v(touch),:)).^2,'all');
 active=rot90(active);L=rot90(L);
end
end
