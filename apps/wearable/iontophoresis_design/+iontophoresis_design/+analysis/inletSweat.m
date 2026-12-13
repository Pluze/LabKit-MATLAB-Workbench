function response=inletSweat(r,centre,diameterMM)
% Secretion available to an ideal circular inlet with complete capture.
response=[];
h=r.step;
radius=diameterMM/2;
if ~iontophoresis_design.analysis.inletFits(r,centre(1),centre(2),radius)
    return
end
dx=r.x-centre(1);
dy=r.y-centre(2);
columns=abs(dx)<radius+h/2;
rows=abs(dy)<radius+h/2;
weights=iontophoresis_design.analysis.circularInletWeights(dx(columns),dy(rows),h,radius);
t=r.sweat.timeMin;
local=double(r.sweat.rateDensity(rows,columns,:,:));
rate=reshape(sum(local.*(weights/100),[1 2]),numel(t),2);
volume=cumtrapz(t,rate);
[peak,k]=max(rate,[],1);
% Each scenario peaks at its own time. Divide out its per-gland flow
% to recover integrated recruitment without rounding to whole pores.
peakGlandEquivalents=peak*1000./r.sweat.referenceRateNLMinPerGland;
response=struct("peakGlandEquivalents",peakGlandEquivalents,"timeMin",t,"rate",rate,"volume",volume, ...
    "peak",peak,"peakTime",reshape(t(k),1,[]),"meanRate",volume(end,:)/(t(end)-t(1)), ...
    "areaMM2",sum(weights,"all"));
end
