function distance = gradientCosts(outer,inner)
% Bidirectional Mahalanobis gradient compatibility. Include one gray
% and three independent one-code RGB perturbations with both signs to
% keep flat and monochrome profiles nonsingular (8-bit sampling).
noise = [zeros(1,3);ones(1,3);-ones(1,3);eye(3);-eye(3)]/255;
n = size(outer,1);
distance = zeros(n,n);
opposite = flip(outer,2);
for i=1:n
    sample = reshape(outer(i,:,:)-inner(i,:,:),[],3);
    data = [sample;noise];
    centered = data-mean(data,1);
    scatter = (centered.'*centered)/(size(data,1)-1);
    delta = reshape(opposite-outer(i,:,:),[],3)-mean(sample,1);
    whitened = scatter\delta.';
    squared = sum(whitened.'.*delta,2);
    distance(i,:) = sum(reshape(squared,n,[]),2).';
end
distance = distance+distance.';
distance = distance/max(eps,median(distance(:)));
end
