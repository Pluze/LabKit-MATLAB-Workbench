function votes = baselineVotes(inks,width,height,order)
% In Latin text, ink usually ends more abruptly at the baseline than
% above the lower-case letters. Compare the mass just before and after
% white space, away from scanner shadows at the two sides.
rows = zeros(height,numel(inks));
area = 0;
crossings = 0;
for k=1:numel(inks)
    if nargin==4
        % Narrow cuts spread a word across multiple strips. Align the
        % whole page before comparing line endings. Exclude the rim
        % and measure ink relative to local paper under changing light.
        id = mod(order(k)-1,numel(inks))+1;
        paper = 1-inks{id}(:,2:end-1);
        levels = sort(paper,1);
        dark = paper<(2/3)*levels(ceil(.9*height),:);
        if order(k)>numel(inks)
            dark = flipud(dark);
        end
        rows(:,k) = sum(dark,2);
    else
        % Ignore scanner shadows and use up to forty central columns.
        inset = max(0,ceil((width(k)-40)/2));
        dark = inks{k}(:,1+inset:end-inset)>1/3;
        rows(:,k) = mean(dark,2);
    end
    area = area+nnz(dark);
    crossings = crossings+nnz(diff(double(dark),1,1));
end
% Two crossings per vertical stroke give a scale in sensor pixels.
stroke = 2*area/max(1,crossings);
if nargin==4
    rows = sum(rows,2)/sum(width-2);
    white = rows<=1/32;
    lag = min(floor(height/4),max(1,round(stroke/2)));
    votes = rows(1:end-lag).*white(1+lag:end)-rows(1+lag:end).*white(1:end-lag);
    return
end
votes = zeros(1,numel(inks));
white = rows<=1/32;
for lag=unique(min(floor(height/4),max(1,round(stroke*[.25 .5 1]))))
    above = sum(rows(1:end-lag,:).*white(1+lag:end,:),1);
    below = sum(rows(1+lag:end,:).*white(1:end-lag,:),1);
    votes = votes+(above-below)./max(1,above+below);
end
end
