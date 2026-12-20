function [localArea,gradient] = areaPlane(xy,areas)
% Projected area scales with inverse depth cubed. A pinhole camera therefore
% makes the cube root of the area affine in normalized image coordinates.
localArea = [];
gradient = [];
% An affine fit needs three independent terms. Require additional pieces
% to reject merged or clipped components before estimating the slope.
minimumSamples = 10;
minimumInliers = 8;
if numel(areas) < minimumSamples
    return
end
base = median(areas);
design = [ones(numel(areas),1) xy];
target = (areas(:)/base).^(1/3);
% Start with roughly one third to three times the median projected area.
valid = target > .68 & target < 1.48;
% The tolerance is in cube-root units, about a quarter tile in area.
inlierTolerance = .085;
for pass = 1:4
    if nnz(valid) < minimumInliers || rank(design(valid,:)) < 3
        return
    end
    fit = design(valid,:) \ target(valid);
    predicted = design*fit;
    valid = abs(predicted-target) < inlierTolerance;
end
% The inferred tilt should survive removal of either extreme observation.
% An isolated fragment far from the other pieces can overstate the span.
span = sort(predicted(valid));
minimumSpan = .19;
minimumConsensus = .70;
maximumResidualRatio = .55;
if numel(span) < max(minimumInliers,minimumConsensus*numel(areas)) || ...
        min(predicted) < .55 || max(predicted) > 1.7 || ...
        span(end-1)-span(2) < minimumSpan || ...
        median(abs(predicted-target)) > maximumResidualRatio*median(abs(target-1))
    return
end
localArea = base*predicted.^3;
gradient = fit(2:3)/fit(1);
end
