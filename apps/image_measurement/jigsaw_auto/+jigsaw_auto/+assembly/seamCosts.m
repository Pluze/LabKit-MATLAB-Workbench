function distance = seamCosts(bands,spread)
% Four parallel observations one pixel apart, ordered from cut to interior.
% Estimate the tangent of a continuing line in the piece's own frame.
n = size(bands,1)/4;
width = size(bands,2);
before = [1:n 1:3*n];
after = [n+1:4*n 3*n+1:4*n];
step = repelem([1;.5;.5;1],n);
pad = [1 1 1:width width width];
along = zeros(n,width);
cross = zeros(n,width);
kernel = [1 4 6 4 1]/16;
for channel=1:3
    sample = bands(:,pad,channel);
    smooth = conv2(sample,kernel,'valid');
    tangent = conv2(sample,[1 2 0 -2 -1]/8,'valid');
    normal = (smooth(before,:)-smooth(after,:)).*step;
    for depth=0:3
        rows = depth*n+(1:n);
        along = along+tangent(rows,:).^2;
        cross = cross+tangent(rows,:).*normal(rows,:);
    end
end
% Integrate the structure tensor over a wider window. At flat colors
% shrink toward no drift using one percent intensity uncertainty.
for pass=1:2
    along = conv2(along(:,pad),kernel,'valid');
    cross = conv2(cross(:,pad),kernel,'valid');
end
slope = cross./(along+12*.01^2);
outer = jigsaw_auto.assembly.transportBand(bands(1:n,:,:),slope);
inner = jigsaw_auto.assembly.transportBand(bands(n+1:2*n,:,:),2*slope);
[near,noise] = jigsaw_auto.assembly.gradientCosts(outer,inner,true,.5,spread);
far = jigsaw_auto.assembly.gradientCosts(bands(2*n+1:3*n,:,:),bands(3*n+1:end,:,:),true,.5);
% Give changes along the cut the same weight as color innovation.
% The derivative changes sign on traversal in the opposite direction.
% Half-weight interior and low frequency cues are more sensitive to
% shading and foreshortening. Use the same positive cost scale as edits.
texture = correlation(diff(outer,1,2),noise/4);
tone = correlation(outer,noise);
loss = near+texture+.5*(log(far+.002)-tone);
distance = exp(loss-median(loss(:)));
end

function similarity = correlation(a,noise)
n = size(a,1);
centered = a-mean(a,2);
unit = centered./sqrt(mean(mean(centered.^2,3),2)+noise);
reference = reshape(unit,n,[]);
opposite = reshape(flip(unit,2),n,[]);
similarity = reference*opposite.'/size(reference,2);
end
