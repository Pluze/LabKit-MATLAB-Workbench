function [distance,floorVariance] = gradientCosts(outer,inner,exposure,continuation,spread)
if nargin<4
    continuation = 0;
end
% Estimate a shared noise floor from within-face color gradients.
% Even a constant band has one code of uncertainty after quantization.
gradient = outer-inner;
centered = gradient-mean(gradient,2);
variance = mean(mean(centered.^2,3),2);
floorVariance = median(variance)+1/255^2;
n = size(outer,1);
distance = zeros(n,n);
opposite = flip(outer,2);
if nargin>=5
    % A fitted light gradient is uncertain near a cast shadow. Regress
    % the common RGB offset on position along the cut. Shrink the extra
    % terms to zero when the desk is uniform or the texture is stronger.
    drift = spread^2/(spread^2+floorVariance);
    along = linspace(-1,1,size(outer,2));
    along = along/sqrt(mean(along.^2));
end
for i=1:n
    sample = reshape(centered(i,:,:),[],3);
    scatter = (sample.'*sample)/size(sample,1)+floorVariance*eye(3);
    % Extrapolate local detail only along registered profiles.
    prediction = outer(i,:,:)+continuation*centered(i,:,:);
    delta = reshape(opposite-prediction,[],3)-mean(reshape(gradient(i,:,:),[],3),1);
    if exposure
        % A change in illumination affects all three channels. Split a
        % uniform offset equally between lighting and genuine image content.
        light = reshape(mean(delta,2),n,[]);
        offset = mean(light,2);
        if nargin>=5
            % At either endpoint of a uniform line the slope has three
            % times the leverage of the mean. Keep the inner band as
            % independent evidence of the original brightness.
            ramp = mean(light.*along,2).*along;
            correction = .5*offset+drift*(.25*offset+.75*ramp);
        else
            correction = .5*repmat(offset,1,size(outer,2));
        end
        delta = delta-correction(:);
    end
    whitened = scatter\delta.';
    squared = sum(whitened.'.*delta,2);
    % A highlight affects a few samples. Use Cauchy loss so a single
    % saturated pixel cannot outweigh the rest of the seam.
    distance(i,:) = mean(log(1+reshape(squared,n,[])),2).';
end
distance = (distance+distance.')/2;
end
