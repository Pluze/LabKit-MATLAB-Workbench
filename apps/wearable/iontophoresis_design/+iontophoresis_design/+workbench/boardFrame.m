function frame=boardFrame(pads,previous)
% Map physical mm to the positive image coordinates of the point editor.
if isempty(pads)
    bounds=[-10 -10;10 10];
    centres=[NaN NaN];
else
    shapes=[pads.shape];
    points=vertcat(shapes.Vertices);
    bounds=[min(points,[],1);max(points,[],1)];
    [cx,cy]=arrayfun(@centroid,shapes);
    centres=[cx(:) cy(:)];
end
if nargin>1 && ~isempty(pads)
    xy=(bounds-previous.origin)/previous.unit+1;
    if all(xy(1,:)>=1) && all(xy(2,:)<=fliplr(previous.size))
        frame=previous;
        frame.points=1+(centres-frame.origin)/frame.unit;
        return
    end
end
margin=max(diff(bounds))*0.25;
frame.origin=bounds(1,:)-margin;
frame.unit=max(diff(bounds)+2*margin)/1000;
frame.size=ceil(fliplr((diff(bounds)+2*margin)/frame.unit))+1;
frame.points=1+(centres-frame.origin)/frame.unit;
end
