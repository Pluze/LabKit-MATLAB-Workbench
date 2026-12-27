function extra = exposedCuts(result)
% A straight page edge can leave a short clipping with only one distinctive
% cut. Keep each detached group rigid. Test every possible integer placement
% in the measured page and add contacts only for an unambiguous fit.
extra = zeros(0,7);
group = result.groups;
[count,anchor] = max(accumarray(group(:),1));
if count==numel(group) || count<=numel(group)/2
    return
end
labels = result.labels;
belongs = [false group==anchor];
labels(~belongs(double(labels)+1)) = 0;
x = find(any(labels,1));
y = find(any(labels,2));
page = labels(y(1):y(end),x(1):x(end));
% Do not infer an enclosing sheet from a sparse configuration.
if nnz(page)<.8*numel(page)
    return
end
rotation = result.rotation(:);
shift = result.shift(:)-complex(x(1)-1,y(1)-1);
pending = unique(group(group~=anchor));
% Every 3 by 3 interior landmark needs an empty 3 by 3 neighborhood.
[row,col] = find(jigsaw_auto.pixels.shrink(page==0,ones(3)));
vacant = complex(col,row);
pairs = cell(1,max(group));
while ~isempty(pending)
    sites = cell(1,numel(pending));
    owners = sites;
    turns = zeros(size(pending));
    moves = turns;
    for k=1:numel(pending)
        block = find(group==pending(k));
        [points,owner] = footprint(result.masks,block,rotation,shift);
        [spin,move] = place(page,vacant,points);
        if isempty(spin)
            continue
        end
        z = spin*points+move;
        near = contacts(page,z,owner);
        if isempty(near)
            continue
        end
        pairs{pending(k)} = near;
        turns(k) = spin;
        moves(k) = move;
        sites{k} = imag(z)+(real(z)-1)*size(page,1);
        owners{k} = owner;
    end
    % Two individually unique fits can claim the same pixels. Reject
    % both, independently of source order, and do not use them as anchors.
    [~,~,id] = unique(vertcat(sites{:}));
    if isempty(id)
        break
    end
    counts = accumarray(id,1);
    claims = reshape(repelem(1:numel(pending),cellfun(@numel,sites)),[],1);
    accepted = turns~=0;
    clash = unique(claims(counts(id)>1));
    accepted(clash) = false;
    pairs(pending(clash)) = {[]};
    if ~any(accepted)
        break
    end
    for k=reshape(find(accepted),1,[])
        block = group==pending(k);
        rotation(block) = turns(k)*rotation(block);
        shift(block) = turns(k)*shift(block)+moves(k);
        page(sites{k}) = owners{k};
    end
    pending = pending(~accepted);
    vacant = vacant(page(imag(vacant)+(real(vacant)-1)*size(page,1))==0);
end
joined = vertcat(pairs{:});
if isempty(joined)
    return
end
i = joined(:,1);
j = joined(:,2);
spin = rotation(j)./rotation(i);
move = (shift(j)-shift(i))./rotation(i);
extra = [i j ones(size(i)) real(spin) imag(spin) real(move) imag(move)];
end

function [points,owner] = footprint(masks,block,rotation,shift)
pixels = cell(numel(block),1);
seed = [];
for k=1:numel(block)
    piece = block(k);
    mask = masks{piece};
    [row,col] = find(mask);
    pixels{k} = rotation(piece)*complex(col,row)+shift(piece);
    if isempty(seed)
        [y,x] = find(conv2(double(mask),ones(3),'same')==9,1);
        if ~isempty(x)
            seed = rotation(piece)*complex(x,y)+shift(piece);
        end
    end
end
points = vertcat(pixels{:});
owner = reshape(repelem(block,cellfun(@numel,pixels)),[],1);
if isempty(seed)
    points = [];
    return
end
% Put a known interior point first to index candidate translations.
index = find(points==seed,1);
points([1 index]) = points([index 1]);
owner([1 index]) = owner([index 1]);
end

function [turn,offset] = place(page,vacant,points)
turn = [];
offset = [];
if isempty(points)
    return
end
[h,w] = size(page);
% Axial and diagonal extremes reject most translations before testing
% every source pixel. A second feasible pose rules out this group.
[~,tips] = max(real(points*exp(1i*(0:7)*pi/4)),[],1);
for spin=[1 1i -1 -1i]
    delta = spin*(points-points(1));
    local = vacant(real(vacant)>-min(real(delta)) & real(vacant)<=w-max(real(delta)) & ...
        imag(vacant)>-min(imag(delta)) & imag(vacant)<=h-max(imag(delta)));
    for j=tips
        z = local+delta(j);
        local = local(page(imag(z)+(real(z)-1)*h)==0);
    end
    for j=1:numel(local)
        z = local(j)+delta;
        if any(page(imag(z)+(real(z)-1)*h))
            continue
        end
        if ~isempty(turn)
            turn = [];
            return
        end
        turn = spin;
        offset = local(j)-spin*points(1);
    end
end
end

function pairs = contacts(page,z,owner)
sample = z+[1 1i -1 -1i];
inside = real(sample)>=1 & real(sample)<=size(page,2) & imag(sample)>=1 & imag(sample)<=size(page,1);
neighbor = zeros(size(sample));
neighbor(inside) = page(imag(sample(inside))+(real(sample(inside))-1)*size(page,1));
[index,~] = find(neighbor);
pairs = unique(sort([owner(index) neighbor(neighbor>0)],2),'rows');
% A second piece or an exposed straight frame must corroborate the cut.
if size(pairs,1)<2 && ~any(~inside(:))
    pairs = zeros(0,2);
end
end
