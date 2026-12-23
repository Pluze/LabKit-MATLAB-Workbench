function links = mergeFragmentCandidates(primary,additional,masks)
% Keep measured primary rankings and add distinct relative poses.
% An angular difference of two degrees or two pixels at the centroid
% distinguishes alternative poses from repeated overlapping windows.
n = numel(masks);
centers = zeros(1,n);
for k=1:n
    [y,x] = find(masks{k});
    centers(k) = complex(mean(x),mean(y));
end
use = false(size(additional,1),1);
for i=1:n
    for j=i+1:n
        base = primary(primary(:,1)==i & primary(:,2)==j,:);
        rows = find(additional(:,1)==i & additional(:,2)==j);
        if isempty(rows)
            continue
        end
        count = size(base,1);
        angles = zeros(count+numel(rows),1);
        positions = angles;
        angles(1:count) = complex(base(:,4),base(:,5));
        positions(1:count) = angles(1:count)*centers(j)+complex(base(:,6),base(:,7));
        for row=reshape(rows,1,[])
            angle = complex(additional(row,4),additional(row,5));
            position = angle*centers(j)+complex(additional(row,6),additional(row,7));
            if any(abs(angles(1:count)-angle)<.035 & abs(positions(1:count)-position)<2)
                continue
            end
            use(row) = true;
            count = count+1;
            angles(count) = angle;
            positions(count) = position;
        end
    end
end
links = [primary;additional(use,:)];
end
