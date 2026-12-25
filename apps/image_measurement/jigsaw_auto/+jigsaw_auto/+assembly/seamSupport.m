function [vote,agreement] = seamSupport(image,labels)
% Compare strips on both sides of each seam, skipping the blurred rim.
% Count each physical pair once so a long flat side cannot dominate.
n = double(max(labels(:)));
total = zeros(n*n,1);
count = zeros(n*n,1);
rgb = reshape(double(image),[],3);
for step=[1 size(labels,1)]
    first = labels;
    if step==1
        first([1:4 end-4:end],:) = 0;
    else
        first(:,[1:4 end-4:end]) = 0;
    end
    p = find(first);
    q = p+step;
    use = labels(p)~=labels(q) & labels(p)==labels(p-2*step) & ...
        labels(p)==labels(p-4*step) & labels(q)==labels(q+2*step) & ...
        labels(q)==labels(q+4*step) & labels(q)>0;
    p = p(use);
    q = q(use);
    if isempty(p)
        continue
    end
    left = rgb(p-2*step,:);
    right = rgb(q+2*step,:);
    % Extrapolate each interior slope one sample towards the join.
    mismatch = 2*(left-right)-rgb(p-4*step,:)+rgb(q+4*step,:);
    loss = mean(abs(mismatch)+abs(left-right),2)/2;
    pair = double(min(labels(p),labels(q)))+n*(double(max(labels(p),labels(q)))-1);
    total = total+accumarray(pair,loss,[n*n 1]);
    count = count+accumarray(pair,1,[n*n 1]);
end
% Four samples span one interior stencil. Half credit at 10% RGB error.
keep = count>=4;
agreement = zeros(n);
agreement(keep) = 1./(1+10*total(keep)./count(keep));
vote = sum(agreement(:))/max(1,n-1);
end
