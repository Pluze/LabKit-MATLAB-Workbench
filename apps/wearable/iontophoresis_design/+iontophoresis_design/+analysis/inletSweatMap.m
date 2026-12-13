function gain=inletSweatMap(r,diameterMM,scenario,metric,reference)
% Volume, peak rate or rate agreement at each valid circular inlet centre.
h=r.step;
radius=diameterMM/2;
valid=iontophoresis_design.analysis.inletFits(r,r.x,r.y(:),radius);
gain=nan(numel(r.y),numel(r.x));
if ~any(valid,"all")
    return
end
reach=ceil(radius/h);
offset=(-reach:reach)*h;
weights=iontophoresis_design.analysis.circularInletWeights(offset,offset,h,radius)/100;
if metric=="Collected sweat volume"
    % Accumulate trapezoids in double precision like the point probe.
    % Stream single frames to avoid copying an entire scenario.
    halfSteps=diff(r.sweat.timeMin(:))/2;
    duration=[0;halfSteps]+[halfSteps;0];
    density=zeros(size(gain));
    for k=1:numel(duration)
        density=density+duration(k)*double(r.sweat.rateDensity(:,:,k,scenario));
    end
    integral=integrateOpening(density);
elseif metric=="Rate match to P"
    if isempty(reference) || reference.volume(end,scenario)<=0, return, end
    integral=iontophoresis_design.analysis.rateMatch(reference,scenario, ...
        @(k) max(0,integrateOpening(r.sweat.rateDensity(:,:,k,scenario))));
else
    integral=zeros(size(gain));
    for k=1:numel(r.sweat.timeMin)
        integral=max(integral,integrateOpening(r.sweat.rateDensity(:,:,k,scenario)));
    end
end
gain(valid)=max(0,integral(valid));

    function total=integrateOpening(density)
        if numel(weights)<=4096
            total=conv2(double(density),weights,"same");
        else
            dims=size(density)+size(weights)-1;
            total=ifft2(fft2(double(density),dims(1),dims(2)).* ...
                fft2(weights,dims(1),dims(2)),"symmetric");
            total=total(reach+(1:numel(r.y)),reach+(1:numel(r.x)));
        end
    end
end
