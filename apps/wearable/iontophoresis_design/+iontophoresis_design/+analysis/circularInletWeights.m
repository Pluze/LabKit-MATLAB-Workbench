function areaMM2=circularInletWeights(xOffset,yOffset,stepMM,radius)
% Exact overlap of a circular inlet with each square grid cell.
xLeft=(xOffset-stepMM/2)/radius;
xRight=(xOffset+stepMM/2)/radius;
yBottom=(yOffset(:)-stepMM/2)/radius;
yTop=(yOffset(:)+stepMM/2)/radius;
area=quadrant(xRight,yTop)-quadrant(xLeft,yTop) ...
    -quadrant(xRight,yBottom)+quadrant(xLeft,yBottom);
areaMM2=max(0,area)*radius^2;
end

function area=quadrant(x,y)
% Signed area from the origin to (x,y) inside a unit disk.
signs=sign(x).*sign(y);
x=min(1,abs(x));
y=min(1,abs(y));
cross=min(x,sqrt(1-y.^2));
area=signs.*(y.*cross+arcIntegral(x)-arcIntegral(cross));
end

function value=arcIntegral(x)
value=(x.*sqrt(max(0,1-x.^2))+asin(x))/2;
end
