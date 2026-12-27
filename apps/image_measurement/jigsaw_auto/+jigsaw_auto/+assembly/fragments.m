function result=fragments(images,masks,sharedPlane,matchable,optimize)
% Register unequal, irregular pieces in continuous image coordinates.
% A complex similarity and a translation map each source into the mosaic.
scales = 1.05.^(-7:7);
if nargin>=3 && sharedPlane
    scales = 1;
end
n=numel(images);
if nargin<4,matchable=true(1,n);end
if nargin<5,optimize=true;end
if n<2 || numel(masks)~=n,error("jigsaw_auto:Fragments","Supply at least two masked pieces.");end
for k=1:n
    mask=logical(masks{k});
    % A cross-cut page can leave short tails at the two ends. A
    % rectangle needs two samples for the edge gradient, not an arc.
    rectangle = all(mask(:)) && min(size(mask))>=2;
    if ~isequal(size(mask),size(images{k},[1 2])) || (~rectangle && nnz(mask)<64)
        error("jigsaw_auto:Mask","Match the mask to the piece. Free outlines require at least 64 pixels.");
    end
    images{k}=labkit.image.im2double(images{k});
    if ismatrix(images{k}),images{k}=repmat(images{k},1,1,3);end
    if matchable(k) && ~rectangle
        mask = jigsaw_auto.assembly.connectedCut(mask);
        if isempty(mask)
            error("jigsaw_auto:Mask","Use one connected outline per piece.");
        end
    end
    masks{k}=mask;
end
if nargin<3 && n>=3
    [pixelLinks,complete] = jigsaw_auto.assembly.rasterContacts(images,masks);
    if complete
        links = sortrows(pixelLinks,3);
        result = jigsaw_auto.assembly.fragmentLayout(images,masks,links,zeros(0,2),zeros(0,2),optimize);
        return
    end
end
links = jigsaw_auto.assembly.fragmentCandidates(images,masks,scales,matchable,5);
result = jigsaw_auto.assembly.fragmentLayout(images,masks,links,zeros(0,2),zeros(0,2),optimize);
end
