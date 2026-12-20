function result = explore(path, image, progress, advance, live)
% Compare full assemblies under distinct foreground hypotheses.
% The green channel probes neutral paper with less sensitivity to warm light.
brightPaperLevel = 190; % Empirical 8-bit cue, only adds a candidate.
border = single(image([1:3 end-2:end], :, 2));
includePaper = median(border(:)) >= brightPaperLevel;
modelCount = 4 + includePaper;
scores = inf(1, modelCount);
counts = zeros(1, modelCount);
solutions = cell(1, modelCount);
masks = cell(1, modelCount);
for model = 1:modelCount
    % The last chromatic split targets implausible counts. A compact
    % factorization alone cannot justify skipping it on an incomplete fit.
    if model == modelCount && any(isfinite(scores) & ...
            arrayfun(@jigsaw_auto.assembly.compactGrid, counts))
        break
    end
    advance((model-1)/modelCount);
    progress(sprintf('Evaluating segmentation %d of %d', model, modelCount));
    if includePaper && model == 1
        mask = jigsaw_auto.sourceFiles.paperMask(image);
    else
        mask = jigsaw_auto.sourceFiles.tableMask(image, model-1-includePaper);
    end
    if any(cellfun(@(prior) isequal(prior, mask), masks(1:model-1)))
        continue
    end
    masks{model} = mask;
    reportProgress = @(fraction) advance((model-1+fraction)/modelCount);
    candidate = jigsaw_auto.assembly.largeSheet(path, progress, reportProgress, ...
        live, [], [], 'auto', false, struct('mask', mask));
    if isempty(candidate)
        continue
    end
    if ~isfield(candidate, 'residual')
        if model == 1
            result = candidate;
            return
        end
        continue
    end
    counts(model) = size(candidate.centers, 1);
    solutions{model} = candidate;
    scores(model) = candidate.residual;
end
if ~any(counts)
    % Even a failed foreground search can have recoverable shadow bridges.
    result = jigsaw_auto.assembly.detailSheet(path,image,progress,live);
    if ~isempty(result)
        result.inspection.fine = true;
    end
    return
end
% Allow tabs and sockets to occupy a quarter of a nominal tile. Both
% excess clipping and lost detections cost two residual units per full
% fraction. These are ranking heuristics, not probabilities of correctness.
areaAllowance = .25;
lossWeight = 2;
for model = find(counts > 0)
    clipped = max(0, solutions{model}.missingArea - areaAllowance);
    lost = 1 - counts(model)/max(counts);
    scores(model) = scores(model) + lossWeight*clipped + lossWeight*lost;
end
[~, best] = min(scores);
if ~isfinite(scores(best))
    % Incomplete grids have no comparable residual. Keep the most evidence.
    [~, best] = max(counts);
end
result = solutions{best};
result.hypothesis = best;
result.candidateScores = scores;
result.candidateCounts = counts;
end
