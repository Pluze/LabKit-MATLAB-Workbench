function [cut,mixed] = textureContrast(image)
% Estimate separate camera responses for body colour and each spatial
% derivative. Grain along one axis is not evidence for a cut across it.
[height,width] = size(image,[1 2]);
margin = max(6,round(.04*height));
band = [3:margin height+1-margin:height-2];
left = single(median(image(1:margin,:,:),1));
right = single(median(image(end+1-margin:end,:,:),1));
[jump,column] = max(min(max(abs(diff(left,1,2)),[],3),max(abs(diff(right,1,2)),[],3)));
if width>=200 && jump>45 && column>.12*width && column<.88*width
    % Exclude the two anti-aliased samples spanning the step. Restore
    % connectivity after comparison in each material's own coordinates.
    [b,c] = jigsaw_auto.sourceFiles.textureContrast(image(:,1:column-1,:));
    [e,f] = jigsaw_auto.sourceFiles.textureContrast(image(:,column+2:end,:));
    cut = [b b(:,end) e(:,1) e];
    mixed = [c c(:,end) f(:,1) f];
    return
end
smooth = zeros(size(image),'single');
dx = smooth;
dy = smooth;
for k=1:3
    channel = single(image(:,:,k));
    smooth(:,:,k) = jigsaw_auto.pixels.box(channel,3);
    dx(:,:,k) = conv2(channel,[1 0 -1],'same');
    dy(:,:,k) = conv2(channel,[1;0;-1],'same');
end
dx(:,[1 end],:) = 0;
dy([1 end],:,:) = 0;
deviation = residual(smooth,band,10);
response = residual(dx,band,0)+residual(dy,band,0);
colour = jigsaw_auto.pixels.box(min(deviation,35),3);
edge = jigsaw_auto.pixels.box(min(response,35),3);
% Two whitened derivatives have six components. Require roughly twice
% that energy, or a single strong outlier with supporting colour. Remove
% the one-sample width contributed by differencing across the boundary.
cut = jigsaw_auto.pixels.openMask(edge>11,ones(3));
cut = jigsaw_auto.pixels.fill(jigsaw_auto.pixels.closeMask(cut,ones(5)),'holes');
cut = jigsaw_auto.pixels.shrink(cut,ones(3));
mixed = jigsaw_auto.pixels.openMask(colour>15,ones(3)) | edge>15;
mixed = jigsaw_auto.pixels.fill(jigsaw_auto.pixels.closeMask(mixed,ones(3)),'holes');
mixed = jigsaw_auto.pixels.shrink(mixed,ones(3));
end

function value = residual(rgb,band,light)
samples = double(reshape(rgb(band,3:end-2,:),[],3));
inliers = true(size(samples,1),1);
for pass=1:3
    center = mean(samples(inliers,:),1);
    matrix = cov(samples(inliers,:))+.25*eye(3)+light*ones(3);
    root = chol(matrix)\eye(3);
    keep = sum(((samples-center)*root).^2,2)<18;
    if nnz(keep)<3
        break
    end
    inliers = keep;
end
value = zeros(size(rgb,[1 2]),'single');
for row=1:512:size(value,1)
    ix = row:min(row+511,size(value,1));
    flat = reshape(rgb(ix,:,:),[],3)-single(center);
    value(ix,:) = reshape(sum((flat*single(root)).^2,2),numel(ix),[]);
end
end
