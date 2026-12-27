function bound = nextContact(distance,rim,exposed)
% Lower bound when one future pose must satisfy two observed sides.
% The extra rows correspond to a vacancy, the rim and an unseen neighbor.
top = [distance;exposed.';rim.';zeros(size(rim.'))];
side = 1:numel(rim);
left = top(:,side-1+4*(mod(side,4)==1));
% Evaluate the union of the best few offers from each neighbor. A pose
% outside both prefixes costs at least the sum of their last offers.
% The bound can therefore grow looser, never more expensive than the
% optimum. Work per ordered pair stays bounded even on a large board.
budget = min(12,numel(rim));
[a,i] = mink(top,budget,2);
[b,j] = mink(left,budget,2);
bound = a(:,end)+b(:,end).';
for k=1:budget
    bound = min(bound,a(:,k)+left(:,i(:,k)).');
    bound = min(bound,b(:,k).'+top(:,j(:,k)));
end
end
