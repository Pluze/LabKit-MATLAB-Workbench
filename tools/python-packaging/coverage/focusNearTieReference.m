function focusNearTieReference(destination, convolutionReference)
%FOCUSNEARTIEREFERENCE Write synthetic Focus Stack sensitivity reference.
%   Add the Focus Stack App and repository root to the MATLAB path first.
%   Optional convolutionReference writes exact double values to a MAT file
%   for isolating convolution and local mean roundoff.
    [x, y] = meshgrid(1:31, 1:23);
    first = double(mod(x, 4) < 2) * 0.5 + double(mod(y, 3) == 1) * 0.25;
    second = first;
    perturbation = 2^-45; % Probe a near tie at floating-point precision.
    second(11, 17) = second(11, 17) + perturbation;
    options = struct("focusWindow", 5, "smoothRadius", 0, "minConfidence", 0);
    result = focus_stack.analysisRun.computeFocusStack({first, second}, options);
    writelines(jsonencode(struct("a", first, "b", second, "output", result)), destination);
    if nargin > 1
        writeConvolutionReference(first, second, convolutionReference);
    end
end

function writeConvolutionReference(first, second, destination)
    % Use the Gaussian and box widths of the synthetic near-tie probe.
    offsets = -3:3;
    kernel = exp(-(offsets .^ 2) ./ 2);
    kernel = kernel ./ sum(kernel);
    images = cat(3, first, second);
    horizontal = zeros(size(images));
    vertical = zeros(size(images));
    energy = zeros(size(images));
    scores = zeros(size(images));
    reduced = zeros(12, 16, 2);
    expanded = zeros(size(images));
    for index = 1:size(images, 3)
        image = images(:, :, index);
        horizontal(:, :, index) = conv2(image, kernel, "same");
        vertical(:, :, index) = conv2(horizontal(:, :, index), kernel.', "same");
        reduced(:, :, index) = focus_stack.analysisRun.resizeImageToSize(vertical(:, :, index), [12 16]);
        expanded(:, :, index) = focus_stack.analysisRun.resizeImageToSize(reduced(:, :, index), size(image));
        energy(:, :, index) = (image - expanded(:, :, index)) .^ 2;
        scores(:, :, index) = labkit.image.meanFilter2(energy(:, :, index), 5);
    end
    save(destination, "images", "kernel", "horizontal", "vertical", "reduced", "expanded", "energy", "scores");
end
