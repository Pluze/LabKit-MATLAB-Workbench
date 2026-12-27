function result = fragments(images,masks,sharedPlane,matchable,optimize)
% Register unequal, irregular pieces in continuous image coordinates.
% A complex similarity and a translation map each source into the mosaic.
n = numel(images);
if n<2 || numel(masks)~=n
    error("jigsaw_auto:Fragments","Supply at least two masked pieces.");
end
if nargin<4
    matchable = true(1,n);
end
if nargin<5
    optimize = true;
end
% Index the signatures of a crowd of elongated cuts. Two pixels across
% the short edge permit an inward sample. A small or broad collection
% still supports comparing individual silhouettes at continuous scales.
paper = false;
if nargin<3 && n>=64
    height = cellfun(@(a) size(a,1),images);
    width = cellfun(@(a) size(a,2),images);
    paper = min([height(:);width(:)])>=2 && median(max(height,width)./min(height,width))>=3;
end
rectangles = true;
for k=1:n
    mask = logical(masks{k});
    rectangle = all(mask(:)) && min(size(mask))>=2;
    rectangles = rectangles && rectangle;
    if ~isequal(size(mask),size(images{k},[1 2])) || (~rectangle && nnz(mask)<64)
        error("jigsaw_auto:Mask","Match the mask to the piece. Free outlines require at least 64 pixels.");
    end
    images{k} = labkit.image.im2double(images{k});
    if ismatrix(images{k})
        images{k} = repmat(images{k},1,1,3);
    end
    if matchable(k) && ~rectangle
        mask = jigsaw_auto.assembly.connectedCut(mask,paper);
        if isempty(mask)
            error("jigsaw_auto:Mask","Use one connected outline per piece.");
        end
    end
    masks{k} = mask;
end
lattice = false;
if paper
    if rectangles
        links = jigsaw_auto.assembly.paperContacts(images);
    else
        links = jigsaw_auto.assembly.paperRims(masks);
    end
    if isempty(links)
        error("jigsaw_auto:NoFit","No distinctive paper edges. Keep full resolution or include more printed pieces.");
    end
    lattice = true;
elseif nargin<3 && n>=3
    [links,lattice] = jigsaw_auto.assembly.rasterContacts(images,masks,rectangles);
end
if lattice
    links = sortrows(links,3);
else
    scales = 1.05.^(-7:7);
    if nargin>=3 && sharedPlane
        scales = 1;
    end
    links = jigsaw_auto.assembly.fragmentCandidates(images,masks,scales,matchable,5);
end
result = jigsaw_auto.assembly.fragmentLayout(images,masks,links,zeros(0,2),zeros(0,2),optimize);
if paper && ~rectangles && any(result.groups~=result.groups(1))
    extra = jigsaw_auto.assembly.exposedCuts(result);
    if ~isempty(extra)
        links = sortrows([links;extra],3);
        result = jigsaw_auto.assembly.fragmentLayout(images,masks,links,zeros(0,2),zeros(0,2),optimize);
    end
end
end
