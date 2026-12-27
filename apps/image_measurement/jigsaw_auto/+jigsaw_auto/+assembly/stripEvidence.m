function path = stripEvidence(samples,spacing)
% A photographed page has a common row grid. Test how much print
% survives two columns before extrapolating any cut.
n = numel(samples);
height = size(samples{1},1);
inks = cell(1,n);
edges = zeros(height,2*n,3);
variation = 0;
change = 0;
width = zeros(1,n);
for k=1:n
    page = mean(samples{k},3);
    width(k) = size(page,2);
    ink = 1-page/max(eps,max(page(:)));
    inks{k} = ink;
    body = ink(:,2:end-1);
    variation = variation+sum((body-mean(body,1)).^2,"all");
    change = change+sum(diff(body,1,1).^2,"all");
    edges(:,k,:) = reshape(ink(:,end:-1:end-2),height,1,3);
    edges(:,k+n,:) = reshape(flipud(ink(:,1:3)),height,1,3);
end
[state,profile,delta] = jigsaw_auto.assembly.stripDirection(inks);
flip = [n+1:2*n 1:n];
smoothRatio = 1/3;
path = [];
if variation<eps
    return
end
if change<variation*smoothRatio^2
    % Low-frequency shading has no repeated text baseline. Extrapolate
    % from the two interior observations outside the uncertain rim.
    seam = 2*edges(:,:,2)-edges(:,:,3);
    seam = movmean(seam,3,1);
    seam = seam-mean(seam,1);
    seam = seam./max(eps,sqrt(sum(seam.^2,1)));
    cost = 1-seam'*flipud(seam(:,flip));
    margin = ones(1,2*n);
    source = "Shading";
    paper = false;
else
    [body,correlation] = pageInk(inks,state);
    [cost,margin] = printCost(edges,body,correlation,state,flip,profile,delta);
    source = "Printed edges";
    paper = true;
end
path = struct('width',width,'height',height,'spacing',spacing, ...
    'state',state,'cost',cost,'margin',margin,'source',source, ...
    'blank',false(1,n),'paper',paper);
end

function [inks,correlation] = pageInk(inks,state)
% Estimate lag-two correlation inside the page. Remove each column's
% exposure and the mean pattern of text rows before measuring ink.
n = numel(inks);
rows = zeros(size(inks{1},1),1);
columns = 0;
for k=1:n
    body = inks{k}(:,2:end-1);
    if state(k)>n
        body = flipud(body);
    end
    inks{k} = body;
    rows = rows+sum(body,2);
    columns = columns+size(body,2);
end
common = rows/columns;
energy = 0;
cross = 0;
for k=1:n
    body = inks{k}-common;
    body = body-mean(body,1);
    inks{k} = body;
    left = body(:,1:end-2);
    right = body(:,3:end);
    energy = energy+sum(left.^2+right.^2,"all");
    cross = cross+sum(left.*right,"all");
end
correlation = 2*cross/max(eps,energy);
end

function [cost,margin] = printCost(edges,body,correlation,state,flip,profile,delta)
% Align rectified baselines and subtract the shared line structure.
levels = edges-mean(edges,1);
background = mean([levels(:,state,:) flipud(levels(:,flip(state),:))],2);
levels(:,state,:) = levels(:,state,:)-background;
levels(:,flip(state),:) = levels(:,flip(state),:)-flipud(background);
% A shift of two columns changes a profile by 2*(1-rho) times its
% energy. Below half its RMS contrast, a line still spans the rim.
if 2*(1-correlation)<.5^2
    levels = levels-movmean(levels,11,1);
    observed = levels(:,:,2);
    predicted = 2*observed-levels(:,:,3);
    gain = normalizeInk(predicted).'*flipud(normalizeInk(observed(:,flip)))/size(edges,1);
    % On a ruled page the lines can reach both edges. Limit evidence
    % from an exposed end to a small fraction of a matched stroke.
    strength = sqrt(mean((edges(:,:,1)-mean(edges(:,:,1),1)).^2,1));
    margin = .3*min(1,strength/max(eps,2*median(strength)));
else
    % A broad stroke can be compared at full contrast. As horizontal
    % correlation decays on both sides, fit the shared line profile
    % to each edge and reduce its weight in the match.
    loss = (1-max(0,correlation))^2;
    full = edges-mean(edges,1);
    rows = full-levels;
    amplitude = sum(full.*rows,1)./max(eps,sum(rows.^2,1));
    levels = levels-loss*(amplitude-1).*rows;
    gain = (continuity(levels,body,flip,1)+continuity(levels,body,flip,2) ...
        +(1-loss)*continuity(levels,body,flip,3))/(3-loss);
    % Reward an exposed margin only below half the typical ink RMS.
    strength = mean((edges(:,:,2)-mean(edges(:,:,2),1)).^2,1);
    margin = min(1,strength/max(eps,.5^2*median(strength)));
end
cost = 1-.5*(gain+gain(flip,flip).');
% A mismatch of line direction costs at most one full correlation
% range. Blank strips carry no directional evidence.
confidence = abs(profile'*delta)./max(eps,norm(profile)*sqrt(sum(delta.^2,1)));
% Each strip contributes two unit vectors, one for ink and one for
% strokes. Downweight the prior by their shared fraction of energy.
agreement = norm(profile)^2/(2*numel(state)^2);
penalty = 2*min(confidence.',confidence)*min(1,agreement);
cost(state,flip(state)) = cost(state,flip(state))+penalty;
cost(flip(state),state) = cost(flip(state),state)+penalty;
end

function gain = continuity(levels,body,flip,scaleIndex)
% Within each band, learn correlations from intact neighboring columns.
sides = normalizeInk(band(levels,scaleIndex));
[height,count,depth] = size(sides);
flat = reshape(sides,[],depth);
within = (flat.'*flat)/(height*count);
% A five percent variance floor limits the influence of near-duplicate
% samples when a stroke is wider than the three measured columns.
precision = (within+.05*eye(depth))\eye(depth);
% Average the two limiting separations, intact edges or one pixel
% of uncertain coverage lost on each side of the seam.
lag = zeros(1,2*depth+1);
mass = lag;
for k=1:numel(body)
    ink = band(body{k},scaleIndex);
    for d=1:min(numel(lag),size(ink,2)-1)
        a = ink(:,1:end-d);
        b = ink(:,d+1:end);
        lag(d) = lag(d)+2*sum(a.*b,"all");
        mass(d) = mass(d)+sum(a.^2+b.^2,"all");
    end
end
lag = lag./max(eps,mass);
offset = (1:depth).'+(0:depth-1);
across = (lag(offset)+lag(offset+2))/2;
weights = precision*across*precision;
% Equalize the variance of a chance match under independent ink.
scale = sqrt(max(eps,trace(weights.'*within*weights*within)));
products = jigsaw_auto.assembly.stripProducts(permute(sides,[1 3 2]),flip);
gain = reshape(products*weights(:),count,count)/(height*scale);
end

function x = band(x,scaleIndex)
% A zero-phase difference pyramid at two and five pixels either side.
if scaleIndex==1
    x = x-movmean(x,5,1);
elseif scaleIndex==2
    x = movmean(x,5,1)-movmean(x,11,1);
else
    x = movmean(x,11,1);
end
end

function signal = normalizeInk(signal)
% Three percent contrast floor for faint ink and JPEG noise.
signal = signal./sqrt(mean(signal.^2,1)+.03^2);
end
