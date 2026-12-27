function [guided,model] = squareWitness(cost,rim)
% Balance the competing proposals for each physical side. The unpaired
% state is a gap or an outer edge. A third of one log-cost unit is
% comparable to the uncertainty in a single contour measurement.
temperature = .30;
count = numel(rim);
edge = (1:count).';
same = ceil(edge/4)==ceil(edge.'/4);
% Let a supported square vote at the adjacent corners. Four updates
% propagate across a run of overlapping squares. Reset to the measured
% price each time, so a cycle cannot keep earning its previous bonus.
outside = exp(-rim/temperature);
guided = cost;
for level=1:4
    weight = exp(-guided/temperature);
    weight(same) = 0;
    scale = ones(size(rim));
    % Symmetric scaling with one unmatched state per side.
    for pass=1:12
        scale = sqrt(scale.*(outside+weight*(1./scale)));
    end
    probability = weight./(scale*scale.');
    if level==1
        % Only independent measurements may score a completed layout.
        model = struct('probability',probability,'temperature',temperature);
    end
    closure = jigsaw_auto.matching.squarePaths(probability);
    guided = cost-temperature*(closure+closure.');
    guided(same) = inf;
end
end
