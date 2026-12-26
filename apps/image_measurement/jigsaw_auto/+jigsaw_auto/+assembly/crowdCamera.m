function [trials,bonus] = crowdCamera(masks,origins,frame,trials)
% Propose a camera plane from ensembles of randomly placed planar scraps.
% The proposal is weak evidence: placement can also correlate with shape.
n = numel(masks);
bonus = zeros(size(trials,1),1);
minimumPieces = 32;
if n<minimumPieces
    return
end
center = (fliplr(frame)+1)/2;
xy = zeros(n,2);
area = zeros(n,1);
moment = zeros(n,3);
for k=1:n
    [y,x] = find(masks{k});
    p = [x y];
    centroid = mean(p,1);
    xy(k,:) = (centroid+origins(k,2:3)-1-center)/max(frame);
    area(k) = numel(x);
    p = p-centroid;
    moment(k,:) = mean([p(:,1).^2 p(:,1).*p(:,2) p(:,2).^2],1);
end
baseline = planeLoss([0 0],xy,area,moment);
estimate = [0 0];
best = baseline;
for step=[10 2 .5]
    [u,v] = meshgrid(-4:4);
    candidates = estimate+step*[u(:) v(:)];
    for k=1:size(candidates,1)
        tilt = candidates(k,:);
        if norm(tilt)>40
            continue
        end
        value = planeLoss(tilt,xy,area,moment);
        if value<best
            best = value;
            estimate = tilt;
        end
    end
end
% Require a clear reduction in the joint dispersion before proposing an
% additional plane. The camera estimate can be biased by sorted pieces.
minimumGain = .03;
if baseline-best<minimumGain
    return
end
trials = unique([trials;estimate],'rows','stable');
bonus = zeros(size(trials,1),1);
% A small contribution per observed piece lets the independent field
% evidence distinguish nearly tied reconstruction scores.
priorWeight = .3;
for k=1:size(trials,1)
    value = planeLoss(trials(k,:),xy,area,moment);
    bonus(k) = priorWeight*n*max(0,baseline-value);
end
end

function value = planeLoss(tilt,xy,area,moment)
% The inverse planar Jacobian has determinant proportional to the
% reciprocal cube of the projective denominator.
degrees = norm(tilt);
axis = tilt(:)/max(eps,degrees);
radians = degrees*pi/180;
slope = tan(radians);
stretch = 1/cos(radians);
S = eye(2)+(stretch-1)*(axis*axis');
p = xy*S;
denominator = 1+slope*xy*axis;
logArea = log(area)-3*log(denominator);
areaLoss = mean(min(abs(logArea-median(logArea)),1.5));
% Transform second moments by the local inverse Jacobian. Independent
% random orientations should have a nearly isotropic normalized mean.
d2 = denominator.^2;
j11 = S(1,1)./denominator-slope*p(:,1)*axis(1)./d2;
j12 = S(1,2)./denominator-slope*p(:,1)*axis(2)./d2;
j21 = S(2,1)./denominator-slope*p(:,2)*axis(1)./d2;
j22 = S(2,2)./denominator-slope*p(:,2)*axis(2)./d2;
xx = moment(:,1);xyMoment = moment(:,2);yy = moment(:,3);
c11 = j11.^2.*xx+2*j11.*j12.*xyMoment+j12.^2.*yy;
c22 = j21.^2.*xx+2*j21.*j22.*xyMoment+j22.^2.*yy;
c12 = j11.*j21.*xx+(j11.*j22+j12.*j21).*xyMoment+j12.*j22.*yy;
anisotropy = complex(c11-c22,2*c12)./max(eps,c11+c22);
orientationLoss = abs(mean(anisotropy));
orientationWeight = .6;
value = areaLoss+orientationWeight*orientationLoss;
end
