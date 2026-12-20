function reason = fragmentReason(result,seam)
% A path remaining after deleting this edge independently supports the pair.
pair = result.pairs(seam,:);
other = result.pairs;
other(seam,:) = [];
seen = false(1,numel(result.groups));
seen(pair(1)) = true;
for step=1:numel(seen)
    reached = seen(other(:,1)) | seen(other(:,2));
    seen(other(reached,:)) = true;
end
if ~seen(pair(2))
    reason = "No other path links them.";
elseif result.residual(seam)>.5
    reason = "Other cuts align poorly.";
else
    reason = "Other cuts also align.";
end
end
