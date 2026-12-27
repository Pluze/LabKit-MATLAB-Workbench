function [evidence,rim] = deskContrast(rgb,gray)
% Estimate the desk illumination from the frame rim, then downweight
% departures from its plane as the fit expands into the photographed area.
[h,w] = size(gray);
band = max(1,min(14,round(.05*min(h,w))));
x = (0:w-1)/w-.5;
y = (0:h-1)'/h-.5;
rim = true(h,w);
rim(band+1:end-band,band+1:end-band) = false;
field = [double(median(gray(rim)));0;0];
noise = spread(double(gray(rim))-field(1));
step = max(3,ceil(max(h,w)/240));
sites = false(h,w);
sites(1:step:end,1:step:end) = true;
for pass=1:6
    use = sites;
    if pass<=2
        use = rim;
    end
    [rows,cols] = find(use);
    basis = [ones(numel(rows),1) reshape(x(cols),[],1) y(rows)];
    target = double(gray(use));
    residual = target-basis*field;
    % Nine byte levels cover grain and JPEG noise on a plain table.
    weights = 1./(1+(residual/max(9,noise)).^2);
    weighted = basis.'.*weights.';
    field = (weighted*basis)\(weighted*target);
    noise = spread(residual);
end
light = field(1)+field(2)*x+field(3)*y;
% Chroma at fixed brightness detects colored material under shading.
% Raw chroma handles dark grain, where division would amplify noise.
red = single(rgb(:,:,1))-single(rgb(:,:,2));
blue = single(rgb(:,:,3))-single(rgb(:,:,2));
gain = 135./max(45,gray);
color = min(distance(red,blue,rim,2),distance(red.*gain,blue.*gain,rim,1.7));
% Cast shadows and soft reflections can change the table's brightness
% by 15 percent. On a dark table allow a floor of ten byte levels.
evidence = color+((gray-light)./max(10,.15*light)).^2;
end

function value = spread(error)
value = 1.4826*median(abs(error));
end

function value = distance(red,blue,rim,noise)
% Robust squared Mahalanobis distance with a sensor noise floor. Refit
% after clipping the long tail of the two-dimensional color distribution.
samples = double([red(rim) blue(rim)]);
center = median(samples,1);
offset = samples-center;
inliers = true(size(red(rim)));
for pass=1:3
    covariance = cov(offset(inliers,:))+noise^2*eye(2);
    precision = covariance\eye(2);
    inliers = sum((offset*precision).*offset,2)<18;
    if nnz(inliers)<3
        break
    end
end
red = red-center(1);
blue = blue-center(2);
value = precision(1,1)*red.^2+2*precision(1,2)*red.*blue+precision(2,2)*blue.^2;
end
