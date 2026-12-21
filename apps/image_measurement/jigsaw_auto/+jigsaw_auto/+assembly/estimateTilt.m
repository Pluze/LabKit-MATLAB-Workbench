function [tilt,oblique] = estimateTilt(masks,origins,frame)
% Estimate the signed camera slope from independent near-right-angle
% corners. No rectangular layout or piece dimensions are supplied.
n = numel(masks);
observations = zeros(n,3);
for k=1:n
    mask = masks{k};
    curve = contourc(double(jigsaw_auto.pixels.surround(mask,[1 1])),[.5 .5]);
    z = complex(curve(1,2:curve(2,1)),curve(2,2:curve(2,1)))-1-1i;
    % Skip the rounded tip and fit each arm over about half a piece.
    width = sqrt(nnz(mask));
    steps = round(.06*width):round(.57*width);
    if numel(steps)<12 || numel(z)<2*max(steps)
        continue
    end
    [u,e] = arm(z,steps);
    [v,f] = arm(z,-steps);
    cosine = abs(real(u.*conj(v)));
    error = max(e,f);
    % Reject curved cuts and acute corners rather than forcing them square.
    error(cosine>.45) = inf;
    [loss,id] = min(error);
    if loss<.025*width
        offset = origins(k,2:3)-(fliplr(frame)+1)/2;
        point = z(id)+complex(offset(1),offset(2));
        observations(k,:) = [point/max(frame) u(id) v(id)];
    end
end
observations = observations(observations(:,2)~=0,:);
tilt = [0 0];
oblique = [0 0];
if size(observations,1)<3
    return
end
% Fit the two sensor axes first. With at least four votes also estimate
% the direction in the sensor plane. Trim at most one defective corner.
retained = max(3,size(observations,1)-1);
[vertical,lossY] = slope(observations,retained);
[horizontal,lossX] = slope(1i*observations,retained);
if lossX<lossY
    tilt = [horizontal 0];
else
    tilt = [0 vertical];
end
if size(observations,1)<4
    return
end
best = min(lossX,lossY);
azimuth = 0;
% A signed inclination covers the other half turn. Refine the azimuth
% near the best sector without adding every sector to the layout search.
for step=[15 3 .6]
    for direction=azimuth+(-6:6)*step
        unit = exp(1i*direction*pi/180);
        [degrees,loss] = slope(unit*observations,retained);
        if loss<best
            best = loss;
            azimuth = direction;
            oblique = degrees*[imag(unit) real(unit)];
        end
    end
end
% Require a substantial residual reduction and a cross-axis component
% larger than the existing two-degree localization bracket.
if best>.75*min(lossX,lossY) || min(abs(oblique))<2
    oblique = [0 0];
end
end

function [degrees,loss] = slope(data,retained)
degrees = 0;
for step=[10 2 .4 .08]
    trials = degrees+(-4:4)*step;
    trials = trials(abs(trials)<=40);
    angles = trials*pi/180;
    a = project(data(:,1),data(:,2),angles);
    b = project(data(:,1),data(:,3),angles);
    losses = sort(abs(real(a.*conj(b))),1);
    [loss,id] = min(mean(losses(1:retained,:).^2,1));
    degrees = trials(id);
end
end

function [direction,error] = arm(z,steps)
ids = mod((0:numel(z)-1)+steps(:),numel(z))+1;
points = z(ids);
centered = points-mean(points,1);
direction = (steps-mean(steps))*centered;
direction = direction./max(abs(direction),eps);
error = sqrt(mean(imag((points-z).*conj(direction)).^2,1));
end

function ray = project(p,d,angles)
% Direction of a line under inverse perspective, up to a common scale.
x = real(d)+(imag(p).*real(d)-real(p).*imag(d)).*tan(angles);
y = imag(d)./cos(angles);
ray = complex(x,y);
ray = ray./max(abs(ray),eps);
end
