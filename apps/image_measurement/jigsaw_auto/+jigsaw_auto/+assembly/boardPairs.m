function [pairs,board] = boardPairs(distance,sides,rim,searchCost,required)
if nargin<5
    required = [];
end
squareFaces = nargin>=4 && ~isempty(searchCost);
if ~squareFaces
    searchCost = distance;
end
best = inf;
board = [];
pairs = zeros(0,2);
edge = @(x,d) x-mod(x-1,4)+mod(x-1+d,4);
for side=sides
    grid = [side size(distance,1)/(4*side)];
    % Retain competing orientations until both neighbors can vote.
    beamWidth = 300;
    if any(rim)
        % Curved boundaries can fit several sides before a loop closes.
        beamWidth = 800;
    end
    layout = jigsaw_auto.assembly.searchFrame(searchCost,rim,grid,beamWidth,required,squareFaces);
    if isempty(layout)
        continue
    end
    top = layout(1:end-1,:);
    bottom = layout(2:end,:);
    left = layout(:,1:end-1);
    right = layout(:,2:end);
    a = [edge(top(:),2);edge(left(:),1)];
    b = [bottom(:);edge(right(:),3)];
    seams = distance(a+size(distance,1)*(b-1));
    score = mean(seams);
    if squareFaces
        score = sum(seams);
    elseif any(rim)
        exterior = [layout(1,:) edge(layout(end,:),2) ...
            edge(layout(:,1),3).' edge(layout(:,end),1).'];
        score = score*numel(a)+sum(rim(exterior));
    end
    if score<best
        board = layout;
        best = score;
        pairs = [a b];
    end
end
end
