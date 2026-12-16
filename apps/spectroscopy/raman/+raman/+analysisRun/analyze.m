function result = analyze(spectra,p)
% Fixed-work AsLS and cubic local regression on each original grid.
validateattributes(p.lambda,{'double'},{'scalar','finite','>=',0,'<=',1e10});
validateattributes(p.asymmetry,{'double'},{'scalar','>=',0.0001,'<=',0.4999});
validateattributes(p.window,{'double'},{'scalar','>=',0,'<=',101});
validateattributes(p.minWidth,{'double'},{'scalar','positive','finite'});
assert(p.minWidth==fix(p.minWidth),"raman:Width","Use an integer minimum width.");
validateattributes(p.noiseFactor,{'double'},{'scalar','nonnegative','finite'});
assert(all(isfinite([p.low p.high])) && p.low<p.high,"raman:Band","Set increasing band limits.");
assert(p.window==0 || (p.window>=5 && mod(p.window,2)==1), ...
    "raman:Window","Choose zero or an odd window from 5 to 101 samples.");
parts = cell(size(spectra));
for k = 1:numel(spectra)
    item = spectra(k);
    x = item.x;
    y = item.y;
    assert(numel(y)>=p.window,"raman:Short","Reduce the smoothing window for short spectra.");
    item.baseline = baseline(y,p);
    item.corrected = y-item.baseline;
    item.smooth = smoothCubic(item.corrected,p.window);
    item.normalized = nan(size(x));
    item.band = [NaN NaN NaN];
    region = find(x>=p.low & x<=p.high);
    if numel(region)>=2 && x(1)<=p.low && x(end)>=p.high
        [height,index] = max(item.smooth(region));
        item.band = [x(region(index)),height,trapz(x(region),item.smooth(region))];
        if height>0
            item.normalized = item.smooth/height;
        end
    end
    [item.peaks,item.threshold] = candidates(x,item.corrected,item.smooth,p);
    parts{k} = item;
end
result = [parts{:}];
end

function z = baseline(y,p)
z = zeros(size(y));
if p.lambda==0
    return
end
n = numel(y);
D = diff(diff(speye(n),1,1),1,1);
penalty = p.lambda*(D'*D);
weights = ones(n,1);
% Fixed iteration count keeps repeated analyses comparable.
iterations = 20;
for i = 1:iterations
    z = (penalty+spdiags(weights,0,n,n))\(weights.*y);
    weights(:) = 1-p.asymmetry;
    weights(y>z) = p.asymmetry;
end
end

function out = smoothCubic(y,w)
out = y;
if w==0
    return
end
radius = (w-1)/2;
t = (-radius:radius)';
V = [ones(w,1),t,t.^2,t.^3];
% The four polynomial columns are independent for every allowed window.
P = V*(V\eye(w));
out = conv(y,P(radius+1,:),"same");
out(1:radius) = P(1:radius,:)*y(1:w);
out(end-radius+1:end) = P(end-radius+1:end,:)*y(end-w+1:end);
end

function [peaks,threshold] = candidates(x,corrected,y,p)
residual = corrected-y;
if p.window==0
    residual = diff(corrected)/sqrt(2);
end
% Gaussian consistency factor for the median absolute deviation.
sigma = 1.4826*median(abs(residual-median(residual)));
threshold = p.noiseFactor*sigma;
% A run of equal samples contributes only its central index (round down).
edges = [1;find(diff(y)~=0)+1;numel(y)+1];
tops = y(edges(1:end-1));
local = find(tops(2:end-1)>tops(1:end-2) & tops(2:end-1)>tops(3:end) & tops(2:end-1)>0)+1;
indices = floor((edges(local)+edges(local+1)-1)/2);
peaks = zeros(numel(indices),5);
for k = 1:numel(indices)
    i = indices(k);
    % The higher side minimum before a taller sample sets the contour.
    higherLeft = find(y(1:i)>y(i),1,"last");
    higherRight = find(y(i:end)>y(i),1);
    if isempty(higherLeft)
        higherLeft = 1;
    end
    if isempty(higherRight)
        higherRight = numel(y)-i+1;
    end
    contour = max(min(y(higherLeft:i)),min(y(i:i+higherRight-1)));
    prominence = y(i)-contour;
    if prominence<threshold
        continue
    end
    level = y(i)-prominence/2;
    left = find(y(1:i)<=level,1,"last");
    right = i-1+find(y(i:end)<=level,1);
    if isempty(left) || isempty(right)
        continue
    end
    a = left+(level-y(left))/(y(left+1)-y(left));
    b = right-(level-y(right))/(y(right-1)-y(right));
    if b-a>=p.minWidth
        width = diff(interp1((1:numel(x))',x,[a b]));
        peaks(k,:) = [i,x(i),y(i),prominence,width];
    end
end
peaks = sortrows(peaks(peaks(:,1)>0,:),-4);
end
