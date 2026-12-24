function [rotation,shift] = alignSeams(masks,pairs,spin,shift,centers,radius)
% Joint rigid registration on a common photo plane. Measure displacement
% normal to a cut so a long straight run cannot invent a tangential shift.
n = numel(masks);
points = cell(1,n);
normal = points;
for k=1:n
    padded = jigsaw_auto.pixels.surround(masks{k},[1 1]);
    curve = contourc(double(padded),[.5 .5]);
    z = complex(curve(1,2:curve(2,1)),curve(2,2:curve(2,1)))-1-1i-centers(k);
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
maxSteps = 6;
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
    move = [vertcat(design{:});prior]\[vertcat(offset{:});zeros(3*n,1)];
    position = position+complex(move(1:3:end),move(2:3:end)).';
    rotation = rotation.*exp(1i*move(3:3:end).');
end
shift = position-centers.*rotation;
end

function rows = jacobian(direction,z)
rows = [real(direction);imag(direction);real(conj(direction).*1i.*z)].';
end
