function [rotation,shift] = alignSeams(masks,pairs,spin,shift,centers,radius,fitFrame)
% Joint rigid registration on a common photo plane. Measure displacement
% normal to a cut so a long straight run cannot invent a tangential shift.
n = numel(masks);
if nargin<7,fitFrame=false;end
points = cell(1,n);
normal = points;
for k=1:n
    z = jigsaw_auto.assembly.cutOutline(masks{k})-centers(k);
    % Smooth the direction over six crossings to suppress pixel steps.
    tangent = circshift(z,-3)-circshift(z,3);
    % Match the sampling budget of the contour search on large scans.
    take = 1:ceil(numel(z)/400):numel(z);
    points{k} = z(take);
    normal{k} = 1i*tangent(take)./max(eps,abs(tangent(take)));
end
rotation = spin./abs(spin);
position = (centers.*spin+shift)/median(abs(spin));
% One prior observation per degree of freedom fixes the common frame.
% Express a small rotation as displacement at a typical fragment radius.
prior = diag(reshape([ones(2,n);radius],[],1));
% Recompute nearest points after each small rotation.
% Shared frame lines couple distant faces. Allow a second sweep of
% nearest-neighbor updates for the correction to propagate.
sweep = 6;
maxSteps = sweep*(1+double(fitFrame));
% With resolvable scale disagreement, restore the common
% scale on internal contacts before fitting distant exterior lines.
restoreScale = (max(abs(spin))-min(abs(spin)))*2*median(radius)>=.5;
for step=1:maxSteps
    design = cell(size(pairs,1),1);
    offset = design;
    for k=1:size(pairs,1)
        i = pairs(k,1);
        j = pairs(k,2);
        left = points{i}*rotation(i);
        right = points{j}*rotation(j);
        a = normal{i}*rotation(i);
        b = normal{j}*rotation(j);
        [distance,index] = min(abs((left+position(i)).'-(right+position(j))),[],1);
        % Stay within the three-pixel refit band and match only opposing
        % normals within about 45 degrees of one another.
        use = distance<3 & real(a(index).*conj(b))<-.7;
        ids = index(use);
        direction = a(ids)-b(use);
        direction = direction./abs(direction);
        rows = zeros(nnz(use),3*n);
        rows(:,3*i-2:3*i) = jacobian(direction,left(ids));
        rows(:,3*j-2:3*j) = -jacobian(direction,right(use));
        design{k} = rows;
        delta = right(use)+position(j)-left(ids)-position(i);
        offset{k} = real(conj(direction).*delta).';
    end
    border = cell(0,1);
    gap = cell(0,1);
    if fitFrame && (~restoreScale || step>sweep)
        [border,gap] = frameRows(points,normal,rotation,position);
    end
    move = [vertcat(design{:},border{:});prior]\[vertcat(offset{:},gap{:});zeros(3*n,1)];
    position = position+complex(move(1:3:end),move(2:3:end)).';
    rotation = rotation.*exp(1i*move(3:3:end).');
end
shift = position-centers.*rotation;
end

function rows = jacobian(direction,z)
rows = [real(direction);imag(direction);real(conj(direction).*1i.*z)].';
end

function [design,offset] = frameRows(points,normal,rotation,position)
% Straight exterior runs constrain tangential slip across internal seams.
% Eliminate the unknown location of each side by centering its equations.
n = numel(points);
rim = cell(1,n);
for k=1:n
    rim{k} = points{k}*rotation(k)+position(k);
end
boundary = [rim{:}];
[~,axis] = jigsaw_auto.assembly.frameSupport(boundary,0);
design = cell(4,1);
offset = cell(4,1);
for side=1:4
    direction = conj(axis)*1i^side;
    limit = max(real(conj(direction)*boundary));
    blocks = cell(n,1);
    gaps = cell(n,1);
    for k=1:n
        gap = limit-real(conj(direction)*rim{k});
        % The same three-pixel band as the seam fit, with six samples
        % (one tangent span) within about 26 degrees of the frame normal.
        use = gap<3 & abs(real(normal{k}*rotation(k)*conj(direction)))>.9;
        count = nnz(use);
        if count<6,continue,end
        block = zeros(count,3*n);
        block(:,3*k-2:3*k) = jacobian(direction*ones(1,count),points{k}(use)*rotation(k));
        blocks{k} = block;
        gaps{k} = reshape(gap(use),[],1);
    end
    d = vertcat(gaps{:});
    if ~isempty(d)
        rows = vertcat(blocks{:});
        design{side} = rows-mean(rows,1);
        offset{side} = d-mean(d);
    end
end
end
