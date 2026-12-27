function [centers,transforms,contacts] = alignGroups(centers,transforms,span,anchors,cluster)
% Fit the axes of an already connected block from all its centers.
% A gap, a diagonal or a split with inconsistent pitch is not a seam.
% Each occupied position can have at most one east and one south neighbor.
contacts = zeros(2*numel(cluster),2);
count = 0;
for label=unique(cluster(cluster>0))
    ids = find(cluster==label);
    pitch = mean(span(ids));
    position = anchors(ids,:);
    delta = complex(position(:,1),position(:,2));
    delta = delta-delta.';
    near = abs(delta)>.75*pitch & abs(delta)<1.25*pitch;
    if ~any(near,'all')
        continue
    end
    % Parallel and perpendicular neighbors have the same fourth power.
    direction = angle(sum((delta(near)./abs(delta(near))).^4))/4;
    axes = pitch*[cos(direction) -sin(direction);sin(direction) cos(direction)];
    origin = mean(position);
    slots = (position-position(1,:))*axes/pitch^2;
    grid = round(slots);
    if size(unique(grid,'rows'),1)~=numel(ids)
        continue
    end
    % Use one observed pitch as the prior on each axis. The two slopes
    % stay defined even when all the centers are in one straight strip.
    coords = grid-mean(grid);
    basis = ((position-origin).'*coords+axes)/(coords.'*coords+eye(2));
    fitted = origin+coords*basis.';
    if any(sum((fitted-position).^2,2)>(.20*pitch)^2)
        continue
    end
    % A bridge in a single mask cannot establish a rigid seam. In
    % grid coordinates a piece may turn by any multiple of 90 degrees.
    % Reject a common basis if the typical independent shoulder would
    % slide by more than half a tab width over the length of one cut.
    local = basis\reshape(transforms(:,:,ids),2,[]);
    along = local(1,1:2:end)+local(2,2:2:end);
    across = local(2,1:2:end)-local(1,2:2:end);
    slide = min(abs(along),abs(across))./max(eps,hypot(along,across));
    halfTab = 1/8;
    if median(slide)>halfTab
        continue
    end
    centers(ids,1:2) = fitted;
    centers(ids,3) = atan2(basis(2,1),basis(1,1));
    for k=ids
        transforms(:,:,k) = basis/span(k);
    end
    dx = grid(:,1).'-grid(:,1);
    dy = grid(:,2).'-grid(:,2);
    [a,b] = find(dx==1 & dy==0);
    [c,d] = find(dx==0 & dy==1);
    first = reshape(4*ids-3,[],1);
    pairs = [first(a)+1 first(b)+3;first(c)+2 first(d)];
    contacts(count+(1:size(pairs,1)),:) = pairs;
    count = count+size(pairs,1);
end
contacts = contacts(1:count,:);
end
