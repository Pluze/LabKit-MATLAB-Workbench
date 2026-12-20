function mask=fillSheet(mask,step)
% Use vertical strips to bound background index storage on large sheets.
[h,w]=size(mask);
if min(h,w)<3,return,end
if nargin<2,step=max(1,floor(2^22/h));end
for left=1:step:w
 right=min(w,left+step-1);
 pad=32;
 while true
  lo=max(1,left-pad);hi=min(w,right+pad);
  if pad>step || (lo==1 && hi==w)
   % A wide unresolved region would cause repeated full-sheet scans.
   lo=1;hi=w;
  end
  [parts,take]=enclosed(~mask(:,lo:hi),lo==1,hi==w,left-lo,right-lo+1);
  if ~isempty(take) || isempty(parts),break,end
  pad=pad*2;
 end
 % Only complete holes are filled. Removing them cannot disconnect
 % any other background component in a later strip.
 for k=find(take)'
  mask(parts{k}+h*(lo-1))=true;
 end
 clear parts
 if lo==1 && hi==w,return,end
end
end

function [parts,take]=enclosed(bg,first,last,a,b)
% An unresolved component touching the core and a strip cut needs a
% larger halo. Contact with a true image boundary settles it immediately.
h=size(bg,1);len=numel(bg);cc=jigsaw_auto.pixels.components(bg,4);
parts=cc.PixelIdxList;take=false(cc.NumObjects,1);
for k=1:cc.NumObjects
 v=parts{k};
 if (first && v(1)<=h) || mod(v(1)-1,h)==0,continue,end
 outside=false;
 for j=1:65536:numel(v)
  p=v(j:min(j+65535,end));r=mod(p-1,h);
  if any(r==0 | r==h-1) || (first && any(p<=h)) || (last && any(p>len-h))
   outside=true;break
  end
 end
 if outside,continue,end
 if ~(first && last)
  low=min(v);high=max(v);
  if high<=a*h || low>b*h,continue,end
  if low<=h || high>len-h,take=[];return,end
 end
 take(k)=true;
end
end
