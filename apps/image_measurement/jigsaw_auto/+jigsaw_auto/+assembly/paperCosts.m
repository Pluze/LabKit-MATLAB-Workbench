function [distance,stems] = paperCosts(squares)
% Compare strokes and line spacing using only this photograph. All
% orientations put the proposed edge on the right side of the tile.
distance = [];
stems = [];
width = size(squares,1);
count = 4*size(squares,3);
inner = 3:width-2;
span = numel(inner);
body = zeros(span,span,count);
edge = zeros(span,5,count);
for j=1:count
    tile = rot90(squares(:,:,ceil(j/4)),mod(j-1,4));
    paper = jigsaw_auto.assembly.qtl(tile(inner,inner),.9);
    ink = 1-tile/max(.1,paper);
    body(:,:,j) = ink(inner,inner);
    edge(:,:,j) = ink(inner,end:-1:end-4);
end
rows = reshape(mean(body,2),span,count);
rows = rows-mean(rows,1);
contrast = std(reshape(body,[],count),1,1);
energy = std(rows,1,1)./max(eps,contrast);
% Opposite edges have the same projection in reverse order. Average
% the two traversals so roundoff cannot rank a tied half-turn.
opposite = reshape(circshift(reshape(1:count,4,[]),2,1),1,[]);
energy = .5*(energy+energy(opposite));
axis = energy-energy([2:count 1]);
% Letter height must produce a directional difference of at least
% a quarter of the contrast. A single horizon is not a line pattern.
if median(abs(axis))<.25
    return
end
directions = axis(1:4:end)>0;
along = reshape([directions;~directions;directions;~directions],1,[]);
unit = rows./max(.02,std(rows,1,1));
% Resolve 1.5 or more cycles, at least six samples per period.
frequency = (1.5:.25:min(12,span/6)).';
harmonic = exp(2i*pi*frequency*(0:span-1)/span);
power = 2*abs(harmonic*unit(:,along)/span).^2;
if max(mean(power,2))<.5
    return
end
% Vertical strokes in lower-case type end together at the baseline.
% A signed third moment distinguishes a sudden stop from a gradual
% onset. Keep the votes separate from the orientation-free seam model.
activity = reshape(mean(abs(diff(body,1,2)),2),span,count);
drops = -diff(activity,1,1);
stems = sum(drops.^3,1)./max(eps,sum(abs(drops).^3,1));
stems(~along) = 0;
% Desk mixed into the outer pixels changes the apparent paper white.
levels = sort(edge,1);
shade = levels(ceil(span/8),:,:);
edge = (edge-shade)./max(.1,1-shade);
% Compare the stroke residual after removing the expected line shape
% across the page. The other axis keeps the strokes' absolute positions.
ink = zeros(count);
lines = mean(body(:,:,along),2);
ink(along,along) = strokes(body(:,:,along)-lines,edge(:,:,along)-lines);
ink(~along,~along) = strokes(body(:,:,~along),edge(:,:,~along));
% The same print may also have ruled columns. A profile contributes
% only in proportion to how much of the image contrast it explains.
agreement = unit.'*flipud(unit)/span;
agreement = .5*(agreement+agreement(opposite,opposite));
projection = min(1,4*(energy.'*energy)).*log((1+8*max(0,1-agreement))/sqrt(3));
confidence = max(-1,min(1,4*axis));
across = .5*(confidence+confidence.');
phase = rowPhase(body(:,:,~along),edge(:,:,~along));
projection(~along,~along) = projection(~along,~along)+max(0,-across(~along,~along)).*phase;
% A one-unit penalty corresponds to losing a perfect ink match.
% Give the less localized whole-line observation half this weight.
distance = exp(1-abs(across)-ink+.5*projection);
end

function match = strokes(body,edge)
% Learn the covariance of two adjacent five-column bands at intact
% cuts. Whitening both sides reduces the effect of broad dark rules.
[span,depth,count] = size(edge);
samples = zeros(span*(span-2*depth+1)*count,2*depth);
for k=1:2*depth
    block = body(:,k:span-2*depth+k,:);
    samples(:,k) = block(:);
end
samples = samples-mean(samples,1);
joint = samples.'*samples/size(samples,1);
left = depth:-1:1;
right = depth+(1:depth);
within = .5*(joint(left,left)+joint(right,right));
between = .5*(joint(left,right)+joint(right,left));
% Regularize correlated bands by 2.5% intensity uncertainty. Allow
% the clipped edge a larger (8%) noise floor for matching faint ink.
precision = (within+.025^2*eye(depth))\eye(depth);
kernel = precision*between*precision;
edge = edge-mean(edge,1);
power = mean(mean(edge.^2,1),3);
edge = edge.*sqrt(diag(within).'./max(.01^2,power));
weighted = reshape(permute(edge,[1 3 2]),[],depth)*kernel;
weighted = reshape(weighted,span,count,depth);
weighted = reshape(permute(weighted,[1 3 2]),[],count);
scale = sqrt(abs(sum(weighted.*reshape(edge,[],count),1))/span+.08^2*abs(kernel(1,1))+eps);
score = weighted.'*reshape(flipud(edge),[],count)/span;
match = .5*(score+score.')./(scale.'*scale);
end

function phase = rowPhase(body,edge)
% A horizontal cut can fall entirely between lines. Compare its row
% projections with uncut windows on this page, including blank space.
[span,~,count] = size(body);
rim = reshape(mean(edge(:,1:2,:),1),2,count);
opposite = reshape(flipud(reshape(1:count,2,[])),1,[]);
profiles = [rim(:,opposite);reshape(mean(body,1),span,count);flipud(rim)];
profiles = (profiles-mean(profiles,1))./max(.04,std(profiles,1,1));
width = size(profiles,1);
half = min(16,floor(width/4));
windows = zeros(half,(width-2*half+1)*count);
for j=1:half
    piece = profiles(j:width-2*half+j,:);
    windows(j,:) = piece(:).';
end
query = profiles(end-half+1:end,:);
error = sum(query.^2,1).'+sum(windows.^2,1)-2*query.'*windows;
likelihood = exp(-2*max(0,error)/half);
% The same exemplars in reverse order score the other half of a cut.
partners = reshape(1:size(windows,2),[],count);
partners = reshape(flipud(partners(:,opposite)),1,[]);
joint = likelihood*likelihood(:,partners).'/size(windows,2);
freq = mean(likelihood,2);
phase = -log((joint+1e-5)./(freq*freq.'+1e-5));
spread = jigsaw_auto.assembly.qtl(phase,.75)-jigsaw_auto.assembly.qtl(phase,.25);
phase = max(-4,min(4,phase/max(.1,spread)));
end
