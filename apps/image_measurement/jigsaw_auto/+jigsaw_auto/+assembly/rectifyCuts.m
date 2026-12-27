function [tiles,parts,matchable,anchor] = rectifyCuts(images,masks,origins,frame,tilt,matchable)
preserveUnresolved = nargin==6;
if ~preserveUnresolved,matchable=true(size(masks));end
% Inverse sample one pinhole plane. Crop origins are one-based [file x y].
% The longer image dimension approximates focal length in pixels.
focal = max(frame);
center = (fliplr(frame)+1)/2;
tiles = cell(size(images));
parts = cell(size(masks));
anchor = zeros(1,numel(masks));
magnitude = hypot(tilt(1),tilt(2));
axisVector = tilt/max(magnitude,eps);
angle = magnitude*pi/180;
slope = tan(angle)/focal;
stretch = 1/cos(angle);
for k=1:numel(images)
    mask = masks{k};
    if ~matchable(k)
        % Retain the observed face for review without measuring its cuts.
        tiles{k}=images{k};
        parts{k}=mask;
        continue
    end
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
    % Position of the crop's first pixel in the rectified camera plane.
    anchor(k) = complex(u(1),v(1));
    along = (axisVector(1)*u+axisVector(2)*v)/stretch;
    scale = 1-slope*along;
    u = u-(stretch-1)*along*axisVector(1);
    v = v-(stretch-1)*along*axisVector(2);
    sourceX = u./scale-offset(1);
    sourceY = v./scale-offset(2);
    col = round(sourceX)+1;
    row = round(sourceY)+1;
    valid = row>=1 & col>=1 & row<=h & col<=w;
    % Clip each axis separately so samples beyond a column cannot wrap.
    index = max(1,min(h,row))+h*(max(1,min(w,col))-1);
    rawPart = valid & mask(index);
    rgb = reshape(images{k},[],3);
    tile = reshape(rgb(index(:),:),[size(rawPart) 3]);
    % A projection can sever a narrow neck. A connected source may
    % still have a valid subpixel resampling of that same physical cut.
    part = jigsaw_auto.assembly.connectedCut(rawPart);
    if nnz(part)<64 && ~isempty(jigsaw_auto.assembly.connectedCut(mask))
        [coverage,interpolated] = sampleFace(mask,rgb,sourceX+1,sourceY+1);
        part = jigsaw_auto.assembly.connectedCut(coverage>=.5);
        % Permit a slightly lower coverage threshold only when the
        % complete restored face retains the nearest raster's area.
        if nnz(part)<64
            candidate = jigsaw_auto.assembly.connectedCut(coverage>=.35);
            if nnz(candidate)>=64 && abs(nnz(candidate)-nnz(rawPart))<=.03*nnz(rawPart)
                part = candidate;
            end
        end
        if nnz(part)>=64
            tile = interpolated;
        end
    end
    if nnz(part)<64
        if preserveUnresolved
            matchable(k)=false;
            tiles{k}=images{k};
            parts{k}=mask;
            continue
        end
        tiles = {};
        parts = {};
        return
    end
    parts{k} = part;
    tiles{k} = tile;
end
if preserveUnresolved && nnz(matchable)<2
    tiles={};
    parts={};
end
end

function [coverage,tile] = sampleFace(mask,rgb,x,y)
% Interpolate the foreground coverage and actual foreground colors
% together so a cropped table pixel does not dilute the printed edge.
[h,w]=size(mask);
left=floor(x);top=floor(y);
dx=x-left;dy=y-top;
coverage=zeros(size(x));
color=zeros(numel(x),3);
for i=0:1
    for j=0:1
        col=left+i;row=top+j;
        valid=col>=1 & col<=w & row>=1 & row<=h;
        ids=max(1,min(h,row))+h*(max(1,min(w,col))-1);
        weight=((1-i)*(1-dx)+i*dx).*((1-j)*(1-dy)+j*dy);
        weight=weight.*valid.*mask(ids);
        coverage=coverage+weight;
        color=color+weight(:).*double(rgb(ids(:),:));
    end
end
color=color./max(eps,coverage(:));
tile=reshape(cast(color,'like',rgb),[size(x) 3]);
end
