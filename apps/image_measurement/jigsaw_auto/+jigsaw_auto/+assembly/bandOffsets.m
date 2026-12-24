function offsets = bandOffsets(image,labels,centers,pitch)
% Repeated cuts may place whole bands in the wrong order. Keep the two
% outer bands fixed and exchange adjacent runs without rotating a piece.
offsets = [];
direction = 1;
if size(labels,1)>size(labels,2)
    labels = labels.';
    image = permute(image,[2 1 3]);
    direction = 1i;
end
position = real(centers/direction);
origin = min(position);
band = round((position-origin)/pitch)+1;
n = max(band);
% A half-pitch separation must still distinguish two neighboring bands.
if pitch<10 || n<4 || any(abs(position-origin-(band-1)*pitch)>pitch/4) || ...
        any(accumarray(band(:),1,[n 1])<2)
    return
end
% Sample across the entire region, including joins between rows.
% Predict continuity from two and four pixels inside each boundary.
height = size(labels,1);
rgb = reshape(double(image),[],3);
leading = zeros(height,n);
trailing = leading;
line = zeros(1,n);
for k=1:n
    line(k) = mean(position(band==k));
    mask = ismember(labels,find(band==k));
    [~,first] = max(mask,[],2);
    [~,last] = max(fliplr(mask),[],2);
    rows = find(sum(mask,2)>=pitch/2);
    leading(rows,k) = rows+height*(first(rows)-1);
    trailing(rows,k) = rows+height*(size(mask,2)-last(rows));
end
pitch = median(diff(line));
cost = inf(n);
for i=1:n
    for j=1:n
        use = trailing(:,i)>0 & leading(:,j)>0;
        if i==j || nnz(use)<height/2
            continue
        end
        p = trailing(use,i);
        q = leading(use,j);
        delta = rgb(p-2*height,:)-rgb(q+2*height,:);
        slope = 2*delta-rgb(p-4*height,:)+rgb(q+4*height,:);
        cost(i,j) = mean(abs(delta(:))+abs(slope(:)));
    end
end
% Only the three interfaces between runs change.
gain = 0;
for i=1:n-3
    for j=i+1:n-2
        for k=j+1:n-1
            before = cost(i,i+1)+cost(j,j+1)+cost(k,k+1);
            after = cost(i,j+1)+cost(k,i+1)+cost(j,k+1);
            if isfinite(before) && before-after>gain
                gain = before-after;
                offsets = direction*pitch*((k-j)*(band>i & band<=j)-(j-i)*(band>j & band<=k));
            end
        end
    end
end
end
