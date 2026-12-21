function [tiles,parts] = rectifyCuts(images,masks,origins,frame,tilt)
% Inverse sample one pinhole plane. Crop origins are one-based [file x y].
% The longer image dimension approximates focal length in pixels.
focal = max(frame);
center = (fliplr(frame)+1)/2;
tiles = cell(size(images));
parts = cell(size(masks));
magnitude = hypot(tilt(1),tilt(2));
axisVector = tilt/max(magnitude,eps);
angle = magnitude*pi/180;
slope = tan(angle)/focal;
stretch = 1/cos(angle);
for k=1:numel(images)
    mask = masks{k};
    [h,w] = size(mask);
    offset = origins(k,2:3)-center;
    x = [0 w-1 0 w-1]+offset(1);
    y = [0 0 h-1 h-1]+offset(2);
    % Stretch only the component along the inclination direction.
    along = axisVector(1)*x+axisVector(2)*y;
    denominator = 1+slope*along;
    x = (x+(stretch-1)*along*axisVector(1))./denominator;
    y = (y+(stretch-1)*along*axisVector(2))./denominator;
    [u,v] = meshgrid(floor(min(x)):ceil(max(x)),floor(min(y)):ceil(max(y)));
    along = (axisVector(1)*u+axisVector(2)*v)/stretch;
    scale = 1-slope*along;
    u = u-(stretch-1)*along*axisVector(1);
    v = v-(stretch-1)*along*axisVector(2);
    col = round(u./scale-offset(1))+1;
    row = round(v./scale-offset(2))+1;
    valid = row>=1 & col>=1 & row<=h & col<=w;
    % Clip each axis separately so samples beyond a column cannot wrap.
    index = max(1,min(h,row))+h*(max(1,min(w,col))-1);
    part = valid & mask(index);
    % A projection can sever a narrow neck. Do not compare a mutilated cut.
    part = jigsaw_auto.assembly.connectedCut(part);
    if nnz(part)<64
        tiles = {};
        parts = {};
        return
    end
    parts{k} = part;
    rgb = reshape(images{k},[],3);
    tiles{k} = reshape(rgb(index(:),:),[size(part) 3]);
end
end
