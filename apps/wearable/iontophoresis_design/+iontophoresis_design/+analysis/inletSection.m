function values=inletSection(r,xy,diameter,scenario,metric,reference)
% Integrate each disk at its actual center. Neighboring disks may peak
% at different times, so their peak values cannot be interpolated.
values=nan(size(xy,1),1);
if metric=="Rate match to P" && (isempty(reference) || reference.volume(end,scenario)<=0)
    return
end
for j=1:size(xy,1)
    probe=iontophoresis_design.analysis.inletSweat(r,xy(j,:),diameter);
    if isempty(probe), continue, end
    if metric=="Peak sweat rate"
        values(j)=probe.peak(scenario);
    elseif metric=="Rate match to P"
        values(j)=iontophoresis_design.analysis.rateMatch(reference,scenario,@(k) probe.rate(k,scenario));
    else
        values(j)=probe.volume(end,scenario);
    end
end
end
