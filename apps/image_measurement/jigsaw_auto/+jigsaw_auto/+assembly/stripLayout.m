function result = stripLayout(tiles,masks,path,required,blocked)
% The entire page uses one row grid. Place each strip directly in
% that frame so small rotation errors cannot accumulate along a chain.
[links,order] = jigsaw_auto.assembly.stripChain(path,required,blocked);
n = numel(tiles);
camera = isfield(path,'axis');
if ~camera
    masks = cell(1,n);
end
% Both readings have identical joins. Only trust the text cue above
% twice the scatter of independent random signs. Otherwise minimize
% changes to the orientation supplied by the scanner.
direction = 1-2*(order>n);
votes = 0;
if ~camera
    votes = direction.*path.baseline(mod(order-1,n)+1);
elseif path.paper
    inks = cellfun(@(page) 1-mean(page,3),path.samples,UniformOutput=false);
    votes = jigsaw_auto.assembly.baselineVotes(inks,path.width,path.height,order);
end
readable = abs(sum(votes))>2*norm(votes);
if (readable && sum(votes)<0) || (~readable && sum(direction)<0)
    flip = [n+1:2*n 1:n];
    order = flip(order(end:-1:1));
end
height = path.height;
frame = [height round(sum(path.spacing))];
image = zeros([frame 3],'single');
labels = zeros(frame,'uint32');
rotation = ones(1,n);
shift = zeros(1,n);
centers = zeros(1,n);
cursor = 0;
for pose=order
    id = mod(pose-1,n)+1;
    width = path.spacing(id);
    columns = round(cursor)+1:round(cursor+width);
    center = complex(width+1,height+1)/2;
    if pose>n
        rotation(id) = -1;
    end
    centers(id) = cursor+center;
    if camera
        % Integrate fractional widths first. Rounding each strip before
        % the next join creates a page-wide drift on a long chain.
        tile = path.samples{id};
        if path.paper
            tile = paperRim(tile);
        end
        rotation(id) = rotation(id)/path.axis(id);
        shift(id) = centers(id)-rotation(id)*path.center(id);
    else
        tile = tiles{id};
        masks{id} = true(height,width);
        shift(id) = centers(id)-rotation(id)*center;
    end
    if pose>n
        tile = rot90(tile,2);
    end
    if camera
        u = .5+(columns-cursor-.5)*size(tile,2)/width;
        tile = jigsaw_auto.assembly.samplePhoto(tile,u+1i*(1:height).');
    end
    image(:,columns,:) = tile;
    labels(:,columns) = id;
    cursor = cursor+width;
end
scale = abs(rotation);
rotation = rotation./scale;
chain = links(1:n-1,:);
% Compare both oriented ends with their best unused alternatives. The
% alternative can be a different turn of the same physical strip.
ids = mod(order-1,n)+1;
position = zeros(1,n);
position(ids) = 1:n;
left = min(position(chain(:,1)),position(chain(:,2)));
a = order(left);
b = order(left+1);
other = path.cost;
owner = [1:n 1:n];
other(owner.'==owner) = inf;
other(a+2*n*(b-1)) = inf;
next = min(min(other(a,:),[],2),min(other(:,b),[],1).');
advantage = next-chain(:,3);
result = struct('image',image,'labels',labels,'board',[],'foreground',[], ...
    'cost',chain(:,3),'matrix',[],'groups',ones(1,n),'pairs',chain(:,1:2), ...
    'rotation',rotation,'scale',scale,'shift',shift,'centers',centers, ...
    'residual',zeros(n-1,1),'turns',0,'tiles',{tiles},'masks',{masks}, ...
    'candidates',links,'required',required,'blocked',blocked, ...
    'reciprocal',advantage>0,'stripPath',path,'stripAdvantage',advantage, ...
    'readingCue',readable);
end

function tile = paperRim(tile)
% Estimate a white level per column, ignoring occasional highlights.
% When the lens blends paper with the darker desk, restore the gain
% on the outer two samples only. Keep the captured exposure elsewhere.
levels = sort(mean(tile,3),1);
white = levels(ceil(.9*size(tile,1)),:);
paper = median(white(2:end-1));
% At least half a pixel of paper is required to infer its brightness.
edge = [1 2 numel(white)-1 numel(white)];
gain = paper./max(eps,white(edge));
gain(gain<1 | gain>2) = 1;
tile(:,edge,:) = min(1,tile(:,edge,:).*gain);
end
