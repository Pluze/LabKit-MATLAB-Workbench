function focusNearTieReference(destination)
%FOCUSNEARTIEREFERENCE Write synthetic Focus Stack sensitivity reference.
%   Add the Focus Stack App and repository root to the MATLAB path first.
    [x, y] = meshgrid(1:31, 1:23);
    first = double(mod(x, 4) < 2) * 0.5 + double(mod(y, 3) == 1) * 0.25;
    second = first;
    perturbation = 2^-45; % Probe a near tie at floating-point precision.
    second(11, 17) = second(11, 17) + perturbation;
    options = struct("focusWindow", 5, "smoothRadius", 0, "minConfidence", 0);
    result = focus_stack.analysisRun.computeFocusStack({first, second}, options);
    writelines(jsonencode(struct("a", first, "b", second, "output", result)), destination);
end
