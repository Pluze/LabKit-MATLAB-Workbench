function [summary,peaks] = tables(items)
summary = cell(numel(items),7);
peaks = cell(0,5);
for k = 1:numel(items)
    t = items(k);
    r = NaN;
    ref = items(1);
    if numel(t.x)==numel(ref.x) && max(abs(t.x-ref.x))<0.01*median(diff(t.x)) ...
            && std(t.smooth)>0 && std(ref.smooth)>0
        correlation = corrcoef(t.smooth,ref.smooth);
        r = correlation(1,2);
    end
    n = size(t.peaks,1);
    summary(k,:) = [{char(t.name),sprintf('%.3f',t.band(1))},num2cell([t.band(2:3),r,t.threshold,n])];
    if n>0
        shifts = cellstr(compose("%.3f",t.peaks(:,2)));
        peaks(end+1:end+n,:) = [repmat({char(t.name)},n,1),shifts,num2cell(t.peaks(:,3:5))];
    end
end
end
