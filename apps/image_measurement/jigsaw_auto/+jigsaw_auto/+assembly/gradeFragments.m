function score = gradeFragments(result,key)
% Remove one common similarity, never a separate transform per group.
% Test each possible anchor to keep a single misplaced piece from moving
% every other piece. A pose includes center, angle and sampling scale.
n = numel(key.centers);
centers = zeros(1,n);
for k=1:n
    [y,x] = find(result.masks{k});
    centers(k) = complex(mean(x),mean(y));
end
transform = result.rotation.*result.scale;
placed = transform.*centers+result.shift;
best = -1;
% Allow about four pixels of drift and five degrees of raster uncertainty.
tolerance = .05*key.pitch;
for k=1:n
    align = key.rotation(k)/transform(k);
    distance = abs((placed-placed(k))*align+key.centers(k)-key.centers);
    same = result.groups==result.groups(k);
    positions = same & distance<=tolerance;
    poses = positions & abs(align*transform-key.rotation)<=.09;
    correct = nnz(poses);
    if correct>best
        best = correct;
        score.correct = correct;
        score.positions = nnz(positions);
        score.error = distance;
        score.turns = mod(round(-angle(align)*2/pi),4);
    end
end
score.exact = best==n;
score.summary = compose("%d/%d poses · Groups %d",best,n,numel(unique(result.groups)));
end
