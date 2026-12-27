function [pair,rim] = junctionEvidence(edge)
% A side can meet one other side or the sheet exterior. A join needs
% support at BOTH ends from the same collection of competing matches.
color = seamLoss(edge);
% Perspective and corner localization allow a length discrepancy of
% about one tenth of a fragment. A straight, long side can face outward.
shape = log(1+((edge.span-edge.span.')/.105).^2);
pairPrior = exp(-1.85*(1.3*color+shape));
pairPrior(edge.owner==edge.owner.') = 0;
straight = 1./(1+(edge.rms/.75).^2);
rimPrior = .12*((1+min(2,edge.span))/2).^1.35.*(1.4*straight).^2;
[pair,rim] = normalize(pairPrior,rimPrior);
angleAt = pi-angle(edge.unit./edge.unit(edge.prev));
% Two sectors at a sheet edge span pi. A lone corner spans pi/2.
% Angular uncertainty grows with the number of fitted sides.
wall = 1./(1+((angleAt+angleAt.'-pi)/.14).^2);
corner = 1./(1+((angleAt-pi/2)/.084).^2);
% Circular Gaussian with 0.2 radian spread for a three-way junction.
% Fourier separation sums over the third vertex by matrix products,
% avoiding storage of all triples. The constant term occurs only once.
orders = 0:11;
phase = exp(1i*angleAt*orders);
mass = exp(-.5*(.2*orders).^2);
mass(1) = .5;
mass = mass/sum(mass);
% A small unmatched sector mass accommodates a rounded corner, missing
% vertex or a junction of higher degree. Damping limits positive feedback.
missing = .008;
for pass=1:6
    from = pair(:,edge.prev);
    sector = zeros(size(pair));
    for k=1:numel(mass)
        wave = phase(:,k);
        path = (from.*wave.')*from;
        sector = sector+mass(k)*real(wave.*path.*wave.');
    end
    vote = missing+max(0,sector.')+rim(edge.prev).*rim.'.*wall;
    vote = vote(:,edge.next);
    start = corner.*rim(edge.prev)+sum(from.*wall.*rim(edge.prev),1).';
    finish = corner.*rim+sum(from.*wall.*rim.',2);
    % Soften correlated endpoint votes and scale the one-sided exterior
    % against the mean strength of an interior junction.
    matched = pairPrior.*(vote.*vote.').^.68;
    open = (start+missing).*(finish(edge.next)+missing)/sqrt(mean(vote(:)));
    [updated,outside] = normalize(matched,rimPrior.*open.^.68);
    pair = .2*pair+.8*updated;
    rim = .2*rim+.8*outside;
end
end

function cost = seamLoss(edge)
% Reverse arc length across the join. Keep chromatic changes and reduce
% sensitivity to a common illumination offset across all three channels.
level = edge.level;
reverse = size(level,2):-1:1;
sideCount = numel(edge.span);
cost = zeros(sideCount);
for k=1:numel(reverse)
    a = reshape(level(:,k,:),[],1,3);
    b = reshape(level(:,reverse(k),:),1,[],3);
    delta = a-b;
    signal = mean(delta.^2,3)-.6*mean(delta,3).^2;
    % A five percent color floor covers compression and residual shade.
    noise = .055^2+.23*(edge.variation(:,k)+edge.variation(:,reverse(k)).');
    cost = cost+log(1+signal./noise);
end
cost = cost/numel(reverse);
end

function [pair,rim] = normalize(pair,rim)
% Symmetric matrix scaling preserves reciprocity. Exterior sides have
% only one owner and receive its scale once.
for iteration=1:5
    scale = 1./sqrt(max(eps,sum(pair,2)+rim));
    pair = pair.*scale.*scale.';
    rim = rim.*scale;
end
end
