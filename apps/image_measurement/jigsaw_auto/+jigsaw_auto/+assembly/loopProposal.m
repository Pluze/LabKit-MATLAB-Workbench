function [candidate,gain,links] = loopProposal(board,distance,rim)
% Ask whether the other three contacts around a square support a seam.
% Clockwise and counterclockwise turns look at opposite ends of the seam.
edge = (1:size(distance,1))';
clockwise = edge+1-4*(mod(edge,4)==0);
counter = edge-1+4*(mod(edge,4)==1);

% Subtract the same endpoint baseline used in the frame search. A gap of
% 0.4 log-cost units reduces relative support by one exponential factor.
temperature = .4;
gap = distance-.5*(min(distance,[],2)+min(distance));
affinity = exp(-gap/temperature);
mass = sum(affinity,2);
affinity = affinity./max(1,sqrt(mass*mass'));
% Sum all three-hop walks. Walks only rank candidates. The frame search
% enforces distinct pieces and the final test uses the unmodified costs.
side = affinity(clockwise,:)*affinity(clockwise,counter)*affinity(counter,:)';
% Compress strong support above 1% so one certain loop cannot dominate.
reward = log1p(100*side);
guided = distance-.42*(reward+reward');
beamWidth = 350;
candidate = jigsaw_auto.assembly.searchFrame(guided,rim,size(board),beamWidth);
candidate = jigsaw_auto.assembly.polishFrame(candidate,guided,rim);
[~,mate] = min(distance,[],2);
links = jigsaw_auto.assembly.layoutSupport(candidate,mate) ...
    - jigsaw_auto.assembly.layoutSupport(board,mate);
gain = jigsaw_auto.assembly.frameEnergy(board,distance,rim) ...
    - jigsaw_auto.assembly.frameEnergy(candidate,distance,rim);
end
