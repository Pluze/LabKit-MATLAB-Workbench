function reason = fragmentReason(result,seam)
% A path remaining after deleting this edge independently supports the pair.
pair = result.pairs(seam,:);
if isfield(result,'stripPath')
    if ismember(pair,result.required,'rows')
        reason = "Locked pair.";
    elseif any(result.stripPath.blank(pair))
        reason = "Blank strip. Check order.";
    elseif result.stripAdvantage(seam)==0
        reason = "Equal edge fits.";
    elseif result.reciprocal(seam)
        reason = "Best on both sides.";
    else
        reason = "Closer local fit exists.";
    end
    return
end
other = result.pairs;
other(seam,:) = [];
component = conncomp(graph(other(:,1),other(:,2),[],numel(result.groups)));
% A second orientation at no higher cost is direct evidence of ambiguity.
% Neighboring windows on the same curve are not independent alternatives.
links = result.candidates;
same = links(:,1)==pair(1) & links(:,2)==pair(2);
spin = complex(links(same,4),links(same,5));
relative = result.rotation(pair(2))/result.rotation(pair(1));
% A quarter turn or more changes the facing side of a piece.
opposed = real(spin*conj(relative))<=0;
if any(opposed & links(same,3)<=result.cost(seam))
    reason = "Another turn fits as well.";
elseif component(pair(1))~=component(pair(2))
    reason = "Single link. Check cut.";
elseif result.residual(seam)>.5
    reason = "Loop mismatch. Check cut.";
else
    reason = "Other cuts also align.";
end
end
