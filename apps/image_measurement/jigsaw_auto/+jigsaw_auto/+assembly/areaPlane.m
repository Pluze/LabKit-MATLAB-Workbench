function [slope,shear,first,weight] = areaPlane(areas,center,span,compact)
% A plane projectivity has an inverse-cube Jacobian. At common area
% the cube roots of apparent areas are affine in the sensor coordinates.
area = areas.^(1/3);
xy = [real(center) imag(center)]/span;
if nargin<4
    compact = ones(numel(center),1);
    weight = compact;
    passes = 3;
else
    % Downweight fragments of a face before estimating scale. Rejection
    % settles more slowly when face identities are still uncertain.
    weight = compact.*areas.^.6;
    passes = 7;
end
slope = 0;
first = 0;
for pass=1:passes
    midXY = sum(weight.*xy,1)/sum(weight);
    midArea = sum(weight.*area)/sum(weight);
    design = xy-midXY;
    rows = (design.*weight).';
    gram = rows*design;
    if gram(1,1)*gram(2,2)-gram(1,2)^2<=eps
        break
    end
    gradient = gram\(rows*(area-midArea));
    offset = midArea-midXY*gradient;
    slope = complex(gradient(1),gradient(2))/max(eps,offset)/span;
    % Uncalibrated corner and area estimates share the supported tilt range.
    if abs(slope)*span>tan(40*pi/180) || abs(slope)*span<tan(2*pi/180)
        slope = 0;
    end
    if pass==1
        first = slope;
    end
    residual = (design*gradient+midArea-area)/median(area);
    weight = compact./(1+(12*residual).^2).^2;
end
shear = (slope*span/(1+sqrt(1+(abs(slope)*span)^2)))^2;
end
