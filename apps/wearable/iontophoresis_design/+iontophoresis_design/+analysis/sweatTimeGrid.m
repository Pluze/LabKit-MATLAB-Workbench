function [seconds,rateIndex,startSec,collectionEnd]=sweatTimeGrid(settings,collectionMin)
% Transport starts at pulse onset. Bracket both collection limits.
pulseEnd=settings.duration;
startMin=0;
if isfield(settings,"collectionStartMin"), startMin=settings.collectionStartMin; end
validateattributes(startMin,{'double'},{'scalar','real','finite','nonnegative'});
validateattributes(collectionMin,{'double'},{'scalar','real','finite','positive'});
startSec=startMin*60;
collectionEnd=(startMin+collectionMin)*60;
if ~isfinite(collectionEnd) || collectionEnd<=startSec || collectionEnd/60<=startMin
    error("iontophoresis:CollectionWindow","Choose a finite collection window with distinct start and end times.");
end
validateattributes(pulseEnd,{'double'},{'scalar','real','finite','nonnegative'});
stop=max(pulseEnd,collectionEnd);
step=15;
bandEnd=3600;
% Each subsequent band doubles the time span and sample spacing.
bands=cell(1,2+floor(log2(max(1,stop/bandEnd))));
band=1;
bands{band}=0:step:min(bandEnd,stop);
while bandEnd<stop
    first=bandEnd;
    bandEnd=2*bandEnd;
    step=2*step;
    band=band+1;
    bands{band}=(first+step):step:min(bandEnd,stop);
end
% Only shutdown and the simulation horizon split a transport step.
seconds=unique([bands{1:band} pulseEnd stop]);
firstRate=find(seconds<=startSec,1,"last");
rateIndex=firstRate:find(seconds>=collectionEnd,1);
end
