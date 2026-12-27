function score = frameEnergy(layout,cost,rim,model)
% A pose is the top edge of the piece at this position. Count each
% physical seam once, and charge exterior sides only at the frame.
top = layout;
right = turn(top,1);
bottom = turn(top,2);
left = turn(top,3);
exterior = [top(1,:) right(:,end).' bottom(end,:) left(:,1).'];
score = sum(rim(exterior(exterior>0)));
vertical = contacts(bottom(1:end-1,:),top(2:end,:),cost);
horizontal = contacts(right(:,1:end-1),left(:,2:end),cost);
score = score+sum(vertical(:))+sum(horizontal(:));
probability = model.probability;
% Validate a proposed closure against the four actual joins. A missing
% corner cancels its vote. Two intermediate poses must agree with the
% anchors, each drawn from the same set of directed sides.
vertical = contacts(bottom(1:end-1,:),top(2:end,:),probability);
horizontal = contacts(right(:,1:end-1),left(:,2:end),probability);
cycle = vertical(:,1:end-1).*vertical(:,2:end).*horizontal(1:end-1,:).*horizontal(2:end,:);
% Each interior join belongs to two squares, so count half the
% log-evidence at the scale used to form the side probabilities.
score = score-.5*model.temperature*sum(log1p(numel(rim)^2*cycle(:)));
end

function edge = turn(top,quarter)
edge = top+mod(top-1+quarter,4)-mod(top-1,4);
edge(top==0) = 0;
end

function terms = contacts(first,second,rate)
occupied = first>0 & second>0;
terms = zeros(size(first));
terms(occupied) = rate(first(occupied)+size(rate,1)*(second(occupied)-1));
end
