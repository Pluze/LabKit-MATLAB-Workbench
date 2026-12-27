function drawFragments(ax,detail,s,dense)
% Show the actual transformed pixels, not a straight chord through a tear.
r = s.result;
pair = r.pairs(s.seam,:);
selected = r.labels==pair(1) | r.labels==pair(2);
[y,x] = find(selected);
rows = min(y):max(y);
cols = min(x):max(x);
% Bound the two mask operations by the selected pair, even on a full page.
labels = r.labels(rows,cols);
near = jigsaw_auto.pixels.perimeter(labels==pair(1)) & ...
    jigsaw_auto.pixels.expand(labels==pair(2),ones(7));
[y,x] = find(near);
y = y+rows(1)-1;
x = x+cols(1)-1;
if s.mode=="Pieces"
    if isfield(r,'stripPath')
        showStripPair(ax,r,pair,selected,rows,cols);
    else
        crop = r.image(rows,cols,:);
        % Give white paper a visible edge and narrow pairs room for the title.
        crop(repmat(~selected(rows,cols),1,1,3)) = .55;
        height = numel(rows);
        width = numel(cols);
        pad = ceil(.06*max(height,width));
        margin = pad+max(0,ceil((height-width)/2));
        view = .55*ones(height+2*pad,width+2*margin,3,'single');
        view(pad+(1:height),margin+(1:width),:) = crop;
        image(ax,view);
        axis(ax,'image','off');
        if ~isempty(x)
            hold(ax,'on');
            plot(ax,x-cols(1)+1+margin,y-rows(1)+1+pad,'.',Color=[.95 .56 .04],MarkerSize=4);
            hold(ax,'off');
        end
        title(ax,compose("Pieces %d and %d",pair(1),pair(2)));
    end
elseif s.smooth
    if isfield(r,'stripPath') && isfield(r.stripPath,'tableCenter')
        title(ax,"PNG preview · balanced lighting");
    else
        title(ax,"PNG preview");
    end
else
    hold(ax,'on');
    if ~isempty(x)
        plot(ax,x,y,'.',Color=[1 .82 .05],MarkerSize=3);
    end
    if ~dense || isfield(r,'stripPath')
        z = r.centers(pair);
        if isfield(r,'stripPath')
            z = z+(-1i)^r.turns*1i*[-1 1]*r.stripPath.height/8;
        end
        text(ax,real(z),imag(z),string(pair),BackgroundColor="white",Color="black",HorizontalAlignment="center");
    end
    if isfield(r,'stripPath')
        title(ax,compose("Strips %d + %d · %s",pair(1),pair(2),r.stripPath.source));
    else
        title(ax,compose("Join %d + %d · Groups %d",pair(1),pair(2),numel(unique(r.groups))));
    end
    hold(ax,'off');
end
if isfield(r,'stripPath') && any(r.stripPath.blank(pair))
    axis(detail,'normal');
    title(detail,"Unprinted paper · "+join(string(pair(r.stripPath.blank(pair)))," and "));
    text(detail,.5,.5,"Verify the page edge. Use Repair to lock its neighbor.", ...
        Units="normalized",HorizontalAlignment="center");
    return
end
% Sample the cut along its longer axis so a tall cut remains legible
% in the shallow detail pane. Leave the source colors untouched.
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
title(detail,compose("Original cut · pieces %d and %d",pair(1),pair(2)));
end

function showStripPair(ax,r,pair,selected,rows,cols)
% Retain nearby print as context. An isolated crop of two blank margins
% is visually indistinguishable from an empty axes.
horizontal = mod(r.turns,2)==1;
if horizontal
    transverse = rows;
    along = cols;
else
    transverse = cols;
    along = rows;
end
breadth = numel(transverse);
depth = min(numel(along),max(64,4*breadth));
span = min(size(selected,2-horizontal),round(1.5*depth));
start = max(1,min(size(selected,2-horizontal)-span+1,round(mean(transverse)-span/2)));
transverse = start:start+span-1;
if horizontal
    profile = 1-mean(mean(r.image(transverse,:,:),3),1);
else
    profile = 1-mean(mean(r.image(:,transverse,:),3),2);
end
[~,start] = max(conv(profile,ones(1,depth),'valid'));
along = start:start+depth-1;
if horizontal
    rows = transverse;
    cols = along;
else
    rows = along;
    cols = transverse;
end
crop = r.image(rows,cols,:);
outside = repmat(~selected(rows,cols),1,1,3);
crop(outside) = .65+.3*crop(outside);
image(ax,crop);
axis(ax,'image','off');
hold(ax,'on');
centers = r.centers(pair);
if horizontal
    line = min(imag(centers)+.5*r.stripPath.width(pair))-rows(1)+1;
    plot(ax,[1 numel(cols)],[line line],Color=[.95 .56 .04]);
else
    line = min(real(centers)+.5*r.stripPath.width(pair))-cols(1)+1;
    plot(ax,[line line],[1 numel(rows)],Color=[.95 .56 .04]);
end
title(ax,compose("Strips %d + %d · neighbors in gray",pair(1),pair(2)));
hold(ax,'off');
end
