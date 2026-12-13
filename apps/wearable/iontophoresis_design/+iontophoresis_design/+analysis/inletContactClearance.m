function gapMM=inletContactClearance(pads,center,radius)
% Available translation in any direction before contact. Negative means overlap.
gapMM=Inf;
for k=1:numel(pads)
    shape=pads(k).shape;
    [x,y]=boundingbox(shape);
    dx=max([0 x(1)-center(1) center(1)-x(2)]);
    dy=max([0 y(1)-center(2) center(2)-y(2)]);
    if hypot(dx,dy)-radius>=gapMM
        continue
    end
    if dx==0 && dy==0 && isinterior(shape,center(1),center(2))
        gapMM=-radius;
        return
    end
    % Boundary rings close individually. NaN separators cannot form edges.
    [x,y]=boundary(shape);
    vertices=[x y]-center;
    a=vertices(1:end-1,:);
    edge=diff(vertices);
    lengthSquared=sum(edge.^2,2);
    valid=lengthSquared>0;
    a=a(valid,:);
    edge=edge(valid,:);
    t=max(0,min(1,-sum(a.*edge,2)./lengthSquared(valid)));
    nearest=a+t.*edge;
    gapMM=min(gapMM,min(hypot(nearest(:,1),nearest(:,2)))-radius);
    if gapMM<0
        return
    end
end
end
