function [shift,weight] = edgeTransition(rgb,mid,point,normal,shear,slope,extent,radius,stride)
if nargin<9
    stride = 0;
end
stepSize = .5;
if stride<0
    stepSize = 1;
end
steps = -extent:stepSize:extent;
z = jigsaw_auto.assembly.projectPhoto(point+normal.*steps,shear,slope)+mid;
values = jigsaw_auto.assembly.samplePhoto(rgb,z);
gradient = sqrt(mean((values(:,3:end,:)-values(:,1:end-2,:)).^2,3));
if stride>0
    gradient = gradient.*jigsaw_auto.assembly.edgeFraction(gradient,values(:,3:end,:),stride);
elseif nargin<9
    % Model penumbra as an uncertain exposure along the local desk color.
    % Reduce that component by a factor of three without discarding neutral edges.
    step = values(:,3:end,:)-values(:,1:end-2,:);
    desk = mean(values(:,end-2:end,:),2);
    shadow = sum(step.*desk,3)./max(eps,sum(desk.^2,3));
    gradient = sqrt(mean((step-(2/3)*shadow.*desk).^2,3));
end
offset = steps(2:end-1);
signal = gradient.*exp(-.5*(offset/radius).^2);
[peak,where] = max(signal,[],2);
neighbors = abs(offset-reshape(offset(where),[],1))<=max(.75,stepSize);
power = signal.^2.*neighbors;
shift = (power*offset.')./max(eps,sum(power,2));
if stride<0
    weight = peak./(peak+.07);
else
    weight = (peak./(peak+.075))./sqrt(1+(shift/radius).^2);
end
end
