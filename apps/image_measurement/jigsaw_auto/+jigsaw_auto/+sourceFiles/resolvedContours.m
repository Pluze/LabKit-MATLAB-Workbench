function resolved = resolvedContours(masks)
% Below a tenth of the area, a two-pixel blur band around a typical
% face cannot justify replacing the measured contour by a coarse fit.
% Use the square with the same area to avoid counting noisy pixels twice.
% A connected patch can be the desk itself. Require four faces,
% the minimum for the independent contour consensus.
rim = 2;
resolved = numel(masks)>=4 && 4*rim < .1*sqrt(median(cellfun(@nnz,masks)));
end
