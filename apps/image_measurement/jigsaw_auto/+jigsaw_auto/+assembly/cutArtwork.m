function [images,masks,key,owner] = cutArtwork(art,grid,seed,style)
% Partition one image before shuffling. Only the evaluator receives key.
% A fixed pitch keeps the tab neck several pixels wide after rotation.
pitch = 88;
n = prod(grid);
stream = RandStream('mt19937ar','Seed',seed);
dims = grid*pitch;
art = jigsaw_auto.pixels.resize(labkit.image.im2double(art),dims,'bilinear');
[x,y] = meshgrid(((1:dims(2))-.5)/pitch,((1:dims(1))-.5)/pitch);
if style=="Tabs"
    owner = tabCuts(x,y,grid,stream);
elseif style=="Torn"
    owner = tornCuts(x,y,grid,stream);
else
    error("jigsaw_auto:Style","Choose Squares, Tabs or Torn.");
end
% Rasterization at a junction can leave an isolated pixel. Transfer it
% across an actual shared edge so the partition stays complete.
for id=1:n
    parts = jigsaw_auto.pixels.components(owner==id,4);
    if parts.NumObjects<2
        continue
    end
    [~,body] = max(cellfun(@numel,parts.PixelIdxList));
    for j=1:parts.NumObjects
        if j==body
            continue
        end
        pixels = parts.PixelIdxList{j};
        patch = false(dims);
        patch(pixels) = true;
        edge = jigsaw_auto.pixels.expand(patch,[0 1 0;1 1 1;0 1 0]) & ~patch;
        owner(pixels) = mode(owner(edge));
    end
end
order = randperm(stream,n);
turns = randi(stream,4,1,n)-1;
images = cell(1,n);
masks = images;
centers = zeros(1,n);
for k=1:n
    mask = owner==order(k);
    [rows,cols] = find(mask);
    centers(k) = complex(mean(cols),mean(rows));
    r = min(rows):max(rows);
    c = min(cols):max(cols);
    masks{k} = rot90(mask(r,c),turns(k));
    image = art(r,c,:);
    image(repmat(~mask(r,c),1,1,3)) = 1;
    images{k} = rot90(image,turns(k));
end
key.centers = centers;
key.rotation = exp(1i*turns*pi/2);
key.pitch = pitch;
end

function owner = tabCuts(x,y,grid,stream)
owner = floor(y)+1+grid(1)*floor(x);
for id=1:prod(grid)
    [row,col] = ind2sub(grid,id);
    if row<grid(1)
        owner = tab(owner,y-row,x-col+.5,id,id+1,stream);
    end
    if col<grid(2)
        owner = tab(owner,x-col,y-row+.5,id,id+grid(1),stream);
    end
end
end

function owner = tab(owner,normal,tangent,a,b,stream)
direction = 2*randi(stream,2)-3;
d = direction*normal;
t = tangent+.24*(rand(stream)-.5);
radius = .10+.05*rand(stream);
inside = (d-.13).^2+t.^2<radius^2 | (d>=0 & d<.13 & abs(t)<.064);
if direction>0
    owner(inside) = a;
else
    owner(inside) = b;
end
end

function owner = tornCuts(x,y,grid,stream)
% Warped Voronoi regions have unequal areas and three-way junctions.
% Shear the coordinate field in successive directions to avoid folding.
phase = 2*pi*rand(stream,1,6);
u = x+.10*sin(6*y+phase(1))+.036*sin(15*y+phase(2))+.015*sin(32*y+phase(3));
v = y+.09*sin(7*u+phase(4))+.035*sin(16*u+phase(5))+.012*sin(35*u+phase(6));
nearest = inf(size(x));
owner = zeros(size(x));
for k=1:prod(grid)
    [r,c] = ind2sub(grid,k);
    cx = c-.5+.46*(rand(stream)-.5);
    cy = r-.5+.46*(rand(stream)-.5);
    distance = (u-cx).^2+(v-cy).^2;
    take = distance<nearest;
    owner(take) = k;
    nearest(take) = distance(take);
end
end
