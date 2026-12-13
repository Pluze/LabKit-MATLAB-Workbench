function geometry = measurePads(pads)
% Dimensions are axis-aligned spans. Gap is the minimum boundary distance
% to an opposite-polarity footprint, including concave polygon edges.
n = numel(pads);
geometry = struct("area",zeros(n,1),"width",zeros(n,1),"height",zeros(n,1), ...
    "gap",inf(n,1));
for i=1:n
    shape = pads(i).shape;
    [xb,yb] = boundingbox(shape);
    geometry.width(i) = diff(xb);
    geometry.height(i) = diff(yb);
    geometry.area(i) = area(shape);
    for j=1:i-1
        if strcmp(pads(j).role,pads(i).role)
            continue
        end
        gap = inf;
        for loopA=1:numboundaries(shape)
            [ax,ay] = boundary(shape,loopA);
            a = [ax(1:end-1),ay(1:end-1)];
            for loopB=1:numboundaries(pads(j).shape)
                [bx,by] = boundary(pads(j).shape,loopB);
                b = [bx(1:end-1),by(1:end-1)];
                gap = min([gap,vertexToEdges(a,b),vertexToEdges(b,a)]);
            end
        end
        geometry.gap([i j]) = min(geometry.gap([i j]),gap);
    end
end
end

function gap = vertexToEdges(vertices,polygon)
edge = polygon([2:end 1],:)-polygon;
squared = sum(edge.^2,2);
gap = inf;
for k=1:size(vertices,1)
    delta = vertices(k,:)-polygon;
    t = max(0,min(1,sum(delta.*edge,2)./squared));
    gap = min(gap,min(hypot(delta(:,1)-t.*edge(:,1),delta(:,2)-t.*edge(:,2))));
end
end
