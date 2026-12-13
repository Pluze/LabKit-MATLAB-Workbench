function score=rateMatch(reference,scenario,frame)
% Compare absolute rates without normalizing each curve by its peak.
% Frame returns one sample for a point or a whole map of inlet centers.
ref=reference.rate(:,scenario);
previous=frame(1);
common=zeros(size(previous));
volume=common;
for k=2:numel(ref)
    current=frame(k);
    dt=reference.timeMin(k)-reference.timeMin(k-1);
    volume=volume+dt*(previous+current)/2;
    overlap=(min(previous,ref(k-1))+min(current,ref(k)))/2;
    % Split trapezoids where the piecewise-linear curves cross.
    a=previous-ref(k-1);
    b=current-ref(k);
    crossed=a.*b<0;
    overlap(crossed)=overlap(crossed)+ ...
        abs(a(crossed).*b(crossed)./(a(crossed)-b(crossed)))/2;
    common=common+dt*overlap;
    previous=current;
end
score=min(100,200*common./(volume+reference.volume(end,scenario)));
end
