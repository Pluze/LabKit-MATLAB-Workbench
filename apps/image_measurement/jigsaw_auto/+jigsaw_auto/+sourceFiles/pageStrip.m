function [strip,profile] = pageStrip(rgb)
% A narrow scan may show almost nothing but light paper. Detect a
% continuous sheet before interpreting isolated ink as separate pieces.
strip = [];
profile = [];
if size(rgb,2)>size(rgb,1)
    rgb = rot90(rgb);
end
[h,w,~] = size(rgb);
if w<6 || h<4*w
    return
end
gray = mean(double(rgb),3);
chroma = max(rgb,[],3)-min(rgb,[],3);
paper = gray>140;
% A scanner mat can be wider than the paper. Measure color only where
% light paper is visible and require support along most of the scan.
if mean(any(paper,2))<.8 || median(chroma(paper))>36
    return
end
if all(mean(paper(:,[1 end]),1)>.5)
    strip = rgb;
    profile = zeros(h,2);
    return
end
% Keep a quarter of the range between mat and paper to tolerate surface
% shadows. The ceiling keeps a pale mat from swallowing white paper.
rim = gray(:,[1 end]);
level = median(rim(:));
paper = gray>min(150,level+.25*(240-level));
[~,left] = max(paper,[],2);
[~,right] = max(fliplr(paper),[],2);
edges = [left w+1-right];
% A printed stroke can cross the edge. Clip excursions over two sensor
% pixels from the local median before smoothing the actual knife trace.
guide = movmedian(edges,21,1);
edges = movmean(guide+max(-2,min(2,edges-guide)),3,1);
width = round(median(edges(:,2)-edges(:,1)+1));
if width<6 || width<w/4
    return
end
% Outward displacement has opposite signs on the two faces of a cut.
profile = [-edges(:,1) edges(:,2)];
x = edges(:,1)+(edges(:,2)-edges(:,1)).*linspace(0,1,width);
rows = repmat((1:h).',1,width);
strip = zeros(h,width,3,'uint8');
for k=1:3
    % Round a half-level upward even when the sample coordinate carries
    % the last-bit error of a width-sized floating point interpolation.
    plane = interp2(double(rgb(:,:,k)),x,rows,'linear',255);
    strip(:,:,k) = uint8(plane+4*eps(255*w));
end
end
