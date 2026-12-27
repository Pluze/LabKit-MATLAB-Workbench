function cost = headingEvidence(cost,axis,dimensions)
% Infer whether the camera saw pieces laid out in a common direction.
% A square shape alone says nothing about quarter turns. Accept direction
% evidence only when strong, reciprocal print matches agree as well.
n = numel(axis);
folded = abs(mean(axis.^4));
alignment = max(0,folded-1/sqrt(n));
if alignment==0
    return
end
normal = reshape((axis.*[1 1i -1 -1i]).',[],1);
[sorted,index] = mink(cost,2,2);
mate = index(:,1);
rows = (1:4*n).';
a = rows(mate(mate)==rows & mate>rows);
b = mate(a);
% The smaller of the two margins limits the vote. A log cost gap of
% one square-witness temperature resolves a soft two-way choice.
temperature = .30;
margin = log(sorted(:,2)./max(eps,sorted(:,1)));
weight = 1-exp(-min(margin(a),margin(b))/temperature);
vote = -weight.*real(normal(a).*conj(normal(b)));
% Subtract one random-sign deviation for the tile axes and for the
% texture votes. An inconclusive camera contributes equal odds.
common = alignment*max(0,sum(vote)-norm(vote))/max(eps,sum(weight));
if common>0
    turns = 4/numel(dimensions);
    opposite = max(0,-real(normal*normal'));
    % A smooth angular kernel keeps every incompatible pose available.
    % The likelihood ratio mixes a common direction with uniform turns.
    odds = turns*common/(1-common);
    cost = cost./(1+odds*opposite.^4);
end
end
