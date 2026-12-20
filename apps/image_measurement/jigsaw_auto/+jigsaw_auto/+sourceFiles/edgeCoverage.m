function out=edgeCoverage(I,bg,level)
% Estimate area coverage from the local range of background contrast.
% Keep a one-row halo for the 3-by-3 extrema at each strip boundary.
[h,w,~]=size(I);out=zeros(h,w,'uint8');
block=max(1,floor(2^20/w));
for first=1:block:h
 last=min(h,first+block-1);
 start=max(1,first-1);rows=start:min(h,last+1);
 d=zeros(numel(rows),w,'single');
 for c=1:3,d=max(d,abs(single(I(rows,:,c))-bg(c)));end
 low=jigsaw_auto.pixels.shrink(d,ones(3));high=jigsaw_auto.pixels.expand(d,ones(3));
 v=(d-low)./max(level,high-low);
 out(first:last,:)=uint8(255*v((first:last)-start+1,:));
end
end
