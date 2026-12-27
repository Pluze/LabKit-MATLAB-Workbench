function [state,profile,delta] = stripDirection(inks)
% Infer a common reading direction up to a global half-turn from
% the antisymmetric part of the row projection.
n = numel(inks);
rows = zeros(size(inks{1},1),n);
strokes = zeros(size(rows));
for k=1:n
    ink = inks{k};
    rows(:,k) = mean(ink(:,2:end-1),2);
    inset = min(2,floor((size(ink,2)-2)/2));
    strokes(:,k) = mean(abs(diff(ink(:,inset+1:end-inset),1,2)),2);
end
delta = [asymmetry(rows);asymmetry(strokes)];
[~,seed] = max(sum(abs(delta'*delta),1));
profile = delta(:,seed);
for k=1:5
    reversed = profile'*delta<0;
    profile = sum(delta.*(1-2*reversed),2);
end
state = (1:n)+n*reversed;
end

function delta = asymmetry(rows)
delta = rows-flipud(rows);
delta = delta./max(eps,sqrt(sum(delta.^2,1)));
end
