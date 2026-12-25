function support = pathSupport(links,pairs,visible,masks,pose,placed)
% Withhold each observed contact. Compose local measurements along a
% shortest alternate path, never using coordinates from the fitted board.
n = numel(masks);
centers = zeros(n,1);
for k=1:n
    [y,x] = find(masks{k});
    centers(k) = mean(complex(x,y));
end
radius = sqrt(cellfun(@nnz,masks))/2;
spin = zeros(n);
shift = zeros(n);
for edge=reshape(find(visible),1,[])
    i = pairs(edge,1);
    j = pairs(edge,2);
    rows = find(links(:,1)==i & links(:,2)==j);
    if isempty(rows),continue,end
    [~,best] = min(links(rows,3));
    link = links(rows(best),:);
    a = complex(link(4),link(5));
    t = a*centers(j)+complex(link(6),link(7))-centers(i);
    % The layout may have chosen a different window. A coherent loop
    % cannot validate that placement if its direct measurement disagrees.
    local = (placed(j)-placed(i))/pose(i);
    mismatch = abs(local-t)+radius(j)*abs(pose(j)/pose(i)-a);
    if mismatch>max(4,radius(i)/8)
        continue
    end
    spin(i,j) = a;
    shift(i,j) = t;
    spin(j,i) = 1/a;
    shift(j,i) = -t/a;
end
support = zeros(size(pairs,1),1);
for edge=reshape(find(visible),1,[])
    i = pairs(edge,1);
    j = pairs(edge,2);
    if spin(i,j)==0,continue,end
    a = zeros(1,n);
    t = zeros(1,n);
    a(i) = 1;
    queue = zeros(1,n);
    queue(1) = i;
    last = 1;
    for head=1:n
        if head>last || a(j)~=0,break,end
        k = queue(head);
        next = find(spin(k,:)~=0 & a==0);
        if k==i
            next = next(next~=j);
        end
        a(next) = a(k)*spin(k,next);
        t(next) = t(k)+a(k)*shift(k,next);
        queue(last+(1:numel(next))) = next;
        last = last+numel(next);
    end
    if a(j)~=0
        % Compare center and rim displacement in the same four-pixel
        % or one-eighth-radius band as the geometric contact test.
        drift = abs(t(j)-shift(i,j))+radius(j)*abs(a(j)-spin(i,j));
        support(edge) = max(0,1-drift/max(4,radius(i)/8));
    end
end
end
