function pixels = markSelection(pixels,labels,first,second,picking)
% Show one-pixel boundaries on the picking copy only. Keep every click
% in the coordinate system of the unmodified label image.
cuts = false(size(labels));
cuts(2:end,:) = labels(2:end,:)~=labels(1:end-1,:);
cuts(:,2:end) = cuts(:,2:end) | labels(:,2:end)~=labels(:,1:end-1);
left = labels==first;
right = ~picking & labels==second;
blue = [.05 .44 .96];
gold = [1 .68 .03];
for k=1:3
    channel = pixels(:,:,k);
    channel(cuts) = .4*channel(cuts)+.2;
    channel(left) = .3*channel(left)+.7*blue(k);
    channel(right) = .3*channel(right)+.7*gold(k);
    pixels(:,:,k) = channel;
end
end
