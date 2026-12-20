function drawFragments(ax,detail,s)
% Show the actual transformed pixels, not a straight chord through a tear.
r = s.result;
pair = r.pairs(s.seam,:);
first = r.labels==pair(1);
second = r.labels==pair(2);
near = jigsaw_auto.pixels.expand(first,ones(7)) & jigsaw_auto.pixels.expand(second,ones(7));
selected = first | second;
[y,x] = find(selected);
rows = min(y):max(y);
cols = min(x):max(x);
if s.mode=="Pieces"
    crop = r.image(rows,cols,:);
    crop(repmat(~selected(rows,cols),1,1,3)) = 1;
    image(ax,crop);
    axis(ax,'image','off');
    title(ax,compose("Pieces %d and %d",pair(1),pair(2)));
else
    hold(ax,'on');
    [y,x] = find(near & jigsaw_auto.pixels.perimeter(first));
    if ~isempty(x)
        plot(ax,x,y,'.',Color=[1 .82 .05],MarkerSize=3);
    end
    z = r.centers(pair);
    text(ax,real(z),imag(z),string(pair),BackgroundColor="white",Color="black",HorizontalAlignment="center");
    title(ax,compose("Join %d + %d · Groups %d",pair(1),pair(2), ...
        numel(unique(r.groups))));
    hold(ax,'off');
end
% Sample the cut along its longer axis so a tall cut remains legible
% in the shallow detail pane. Leave the source colors untouched.
[y,x] = find(near & jigsaw_auto.pixels.perimeter(first));
if isempty(x)
    title(detail,"No close contact. Check the gap between the pieces.");
    return
end
if max(x)-min(x)>max(y)-min(y)
    [~,order] = sort(x);
else
    [~,order] = sort(y);
end
sites = order(1+round([.15 .5 .85]*(numel(order)-1)));
strip = ones(33,139,3,'single');
for k=1:3
    row = y(sites(k))+(-16:16);
    col = x(sites(k))+(-22:22);
    takeY = row>=1 & row<=size(r.image,1);
    takeX = col>=1 & col<=size(r.image,2);
    strip(takeY,47*(k-1)+find(takeX),:) = r.image(row(takeY),col(takeX),:);
end
image(detail,strip);
axis(detail,'image','off');
title(detail,"Three close-ups along the cut");
end
