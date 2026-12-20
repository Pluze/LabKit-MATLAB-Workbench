function pos=firstFit(L,empty,z)
% Translate a zero-based footprint in column-major order. Its bounding
% rectangle may have an empty corner. Anchor on a real member instead.
pos=[];span=max(z,[],1);height=size(L,1);
if any(span>=size(L)) || isempty(empty),return,end
offset=z(:,1)+height*z(:,2);
start=empty(:)-min(offset);
start=start(start>=1 & start<=numel(L)-height*span(2) & ...
    mod(start-1,height)<height-span(1));
for first=1:256:numel(start)
 cells=offset+start(first:min(first+255,end))';
 k=find(all(reshape(L(cells),size(cells))==0,1),1);
 if ~isempty(k),pos=cells(:,k);return,end
end
end
