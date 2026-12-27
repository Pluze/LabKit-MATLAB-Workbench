function pixels = balanceLighting(result)
% Estimate a single smooth light field over the photographed table.
% The fitted board and source samples remain unchanged. Two strips may
% be neighbors on the board while having seen very different lighting.
path = result.stripPath;
pixels = rot90(result.image,-result.turns);
labels = rot90(result.labels,-result.turns);
id = double(labels(1,:));
seams = find(diff(id)~=0);
order = id([1 seams+1]);
height = size(pixels,1);
% Sample the center lines in display order, before the user's rotation.
% A smooth field needs only a few measurements per spatial interval.
rows = round(linspace(1,height,min(height,64))).';
spin = real(1i^result.turns*result.rotation.*path.axis);
axis = 1i*sign(spin(order)).*path.axis(order);
point = path.tableCenter(order)+(rows-(height+1)/2).*axis;
% Six intervals per axis keep the basis wider than a typical strip.
% Centering rules out a uniform change in brightness or contrast.
knots = linspace(-.5,.5,7);
grid = knots+1i*knots.';
coordinate = normalizeSpan(real(point))+1i*normalizeSpan(imag(point));
basis = exp(-.5*abs((coordinate(:)-grid(:).')/(knots(2)-knots(1))).^2);
basis = basis-mean(basis,1);
% Stay two pixels inside each side. Cast shadows and JPEG ringing are
% strongest on the first sensor column of a cut.
gray = mean(double(pixels(rows,:,:)),3);
left = gray(:,max(1,seams-2));
right = gray(:,min(size(gray,2),seams+3));
count = numel(rows);
a = basis(1:end-count,:);
b = basis(1+count:end,:);
% Allow additive glare with a smaller range than multiplicative gain.
% A zero fit is the raw picture. Ridge shrinkage anchors unseen regions.
glare = .4;
design = [a.*left(:)-b.*right(:) glare*(a-b)];
delta = right(:)-left(:);
penalty = .0005*numel(delta)*eye(size(design,2));
weight = ones(size(delta));
% Reject texture disagreements and wrong neighbors beyond about ten
% levels on the 8-bit scale. A single bad join must not drive the field.
for pass=1:4
    weighted = (design.*weight).';
    fit = (weighted*design+penalty)\(weighted*delta);
    weight = 1./(1+((delta-design*fit)/.04).^2);
end
profile = basis*reshape(fit,[],2);
% Bound the gain to one stop, then interpolate down each strip. No
% sample crosses a cut and no channel is estimated from a reference.
gain = 1+max(-.5,min(1,profile(:,1)));
lift = glare*max(-.65,min(.65,profile(:,2)));
piece = 1+cumsum([0 diff(id)~=0]);
multiplier = interp1(rows,reshape(gain,count,[]),(1:height).');
offset = interp1(rows,reshape(lift,count,[]),(1:height).');
adjusted = pixels.*single(multiplier(:,piece))+single(offset(:,piece));
pixels = rot90(max(0,min(1,adjusted)),result.turns);
end

function unit = normalizeSpan(value)
low = min(value(:));
unit = (value-low)/max(eps,max(value(:))-low)-.5;
end
