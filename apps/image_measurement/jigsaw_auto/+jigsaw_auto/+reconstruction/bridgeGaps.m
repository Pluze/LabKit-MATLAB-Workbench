function [pixels,filled] = bridgeGaps(result)
% Interpolate short empty runs between accepted neighbors. Each pass reads
% only measured endpoints. Prefer the shortest span at crossings.
pixels = result.image;
labels = double(result.labels);
filled = false(size(labels));
if isempty(result.pairs)
    return
end
n = numel(result.groups);
neighbors = false(n);
pairs = result.pairs;
neighbors(sub2ind([n n],pairs(:,1),pairs(:,2))) = true;
neighbors = neighbors | neighbors.';
% Limit repairs to a few percent of a typical width, never over 8 pixels.
width = median(sqrt(cellfun(@nnz,result.masks)));
limit = min(8,ceil(.04*width));
indices = reshape(1:numel(labels),size(labels));
start = cell(1,2);
stop = start;
span = start;
for axisIndex=1:2
    if axisIndex==2
        indices = indices.';
    end
    empty = labels(indices)==0;
    change = diff([false(1,size(empty,2));empty;false(1,size(empty,2))],1,1);
    [first,col] = find(change==1);
    [last,~] = find(change==-1);
    use = first>1 & last<=size(empty,1) & last-first<=limit;
    left = indices(sub2ind(size(indices),first(use)-1,col(use)));
    right = indices(sub2ind(size(indices),last(use),col(use)));
    keep = neighbors(sub2ind([n n],labels(left),labels(right)));
    start{axisIndex} = left(keep);
    stop{axisIndex} = right(keep);
    span{axisIndex} = last(use)-first(use)+1;
    span{axisIndex} = span{axisIndex}(keep);
end
for lengthInPixels=2:limit+1
    for axisIndex=1:2
        take = span{axisIndex}==lengthInPixels;
        a = start{axisIndex}(take);
        b = stop{axisIndex}(take);
        for step=1:lengthInPixels-1
            weight = step/lengthInPixels;
            ids = a+round((b-a)*weight);
            use = ~filled(ids);
            for channel=0:2
                offset = channel*numel(labels);
                pixels(ids(use)+offset) = (1-weight)*pixels(a(use)+offset)+weight*pixels(b(use)+offset);
            end
            filled(ids) = true;
        end
    end
end
end
