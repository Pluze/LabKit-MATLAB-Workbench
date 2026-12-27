function score = gradeFragments(result,key)
% Remove one common similarity, never a separate transform per group.
% Test each possible anchor to keep a single misplaced piece from moving
% every other piece. A pose includes center, angle and sampling scale.
n = numel(key.centers);
centers = zeros(1,n);
area = zeros(1,n);
moment = zeros(1,n);
for k=1:n
    [y,x] = find(result.masks{k});
    centers(k) = complex(mean(x),mean(y));
    area(k) = numel(x);
    moment(k) = sum(abs(complex(x,y)-centers(k)).^2);
end
transform = result.rotation.*result.scale;
placed = transform.*centers+result.shift;
best = -1;
score.pixelRMSE = inf;
% Allow about four pixels of drift and five degrees of raster uncertainty.
tolerance = .05*key.pitch;
for k=1:n
    align = key.rotation(k)/transform(k);
    distance = abs((placed-placed(k))*align+key.centers(k)-key.centers);
    same = result.groups==result.groups(k);
    positions = same & distance<=tolerance;
    poses = positions & abs(align*transform-key.rotation)<=.09;
    correct = nnz(poses);
    % Exact sum of squared pixel displacement about each centroid. The
    % cross term vanishes because centered source coordinates sum to zero.
    squared = area.*distance.^2+moment.*abs(align*transform-key.rotation).^2;
    rmse = sqrt(sum(squared)/sum(area));
    if correct>best || (correct==best && rmse<score.pixelRMSE)
        score.pixelRMSE = rmse;
        best = correct;
        score.correct = correct;
        score.positions = nnz(positions);
        score.error = distance;
        score.turns = mod(round(-angle(align)*2/pi),4);
    end
end
score.exact = best==n;
score.summary = compose("%d/%d poses · %.2f px RMS",best,n,score.pixelRMSE);
end
