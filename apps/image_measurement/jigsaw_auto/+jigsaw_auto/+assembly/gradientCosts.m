function distance = gradientCosts(outer,inner)
% Estimate a shared noise floor from within-face color gradients.
% Even a constant band has one code of uncertainty after quantization.
gradient = outer-inner;
centered = gradient-mean(gradient,2);
variance = mean(mean(centered.^2,3),2);
floorVariance = median(variance)+1/255^2;
n = size(outer,1);
distance = zeros(n,n);
opposite = flip(outer,2);
for i=1:n
    sample = reshape(centered(i,:,:),[],3);
    scatter = (sample.'*sample)/size(sample,1)+floorVariance*eye(3);
    delta = reshape(opposite-outer(i,:,:),[],3)-mean(reshape(gradient(i,:,:),[],3),1);
    whitened = scatter\delta.';
    squared = sum(whitened.'.*delta,2);
    % A highlight affects a few samples. Use Cauchy loss so a single
    % saturated pixel cannot outweigh the rest of the seam.
    distance(i,:) = mean(log(1+reshape(squared,n,[])),2).';
end
distance = distance+distance.';
distance = distance/max(eps,median(distance(:)));
end
