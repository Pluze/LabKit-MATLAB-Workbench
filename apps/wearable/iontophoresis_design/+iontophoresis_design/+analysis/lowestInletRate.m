function [rate,startMin,windowMin]=lowestInletRate(inlet)
% Lowest mean flow (uL/min) of each piecewise-linear inlet trace.
% Ten minutes is a design comparison interval, not a gland time constant.
t=inlet.timeMin;
windowMin=min(10,t(end)-t(1));
if t(end)-t(1)<=10 || t(end)-windowMin<=t(1)
    rate=inlet.meanRate;
    startMin=repmat(t(1),size(rate));
    return
end
% The derivative of collected volume is the difference between endpoint
% rates. It is linear between knots of either end of the moving window.
last=t(end)-windowMin;
knots=unique([t;t-windowMin]);
knots=knots(knots>=t(1) & knots<=last);
slope=interp1(t,inlet.rate,min(t(end),knots+windowMin))-interp1(t,inlet.rate,knots);
rate=zeros(size(inlet.meanRate));
startMin=rate;
for q=1:numel(rate)
    left=slope(1:end-1,q);
    right=slope(2:end,q);
    rise=find(left<0 & right>=0);
    turns=knots(rise)+(-left(rise)./(right(rise)-left(rise))).*(knots(rise+1)-knots(rise));
    candidates=[t(1);turns;last];
    % Integrate locally so a weak late interval is not lost by subtracting
    % nearly equal accumulated volumes.
    ends=min(t(end),candidates+windowMin);
    edge=interp1(t,inlet.rate(:,q),[candidates ends]);
    volumes=zeros(size(candidates));
    for k=1:numel(candidates)
        inside=t>candidates(k) & t<ends(k);
        volumes(k)=trapz([candidates(k);t(inside);ends(k)], ...
            [edge(k,1);inlet.rate(inside,q);edge(k,2)]);
    end
    [amount,index]=min(volumes);
    rate(q)=amount/windowMin;
    startMin(q)=candidates(index);
end
end
