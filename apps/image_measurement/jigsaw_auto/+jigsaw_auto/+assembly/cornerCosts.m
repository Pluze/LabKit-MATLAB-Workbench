function cost = cornerCosts(distance)
% Compare a join with paths around either adjacent square. Both turns
% must agree with the direct pose and use four distinct pieces.
count = size(distance,1);
face = (1:count)';
piece = ceil(face/4);
next = face+1-4*(mod(face,4)==0);
previous = face-1+4*(mod(face,4)==1);
% The runner-up bounds the evidence available at either endpoint.
[near,choice] = mink(distance,3,2);
scale = max(near(:,2),eps);
relative = distance./sqrt(scale.*scale.');
best = inf(count);
for a=1:3
    left = choice(previous,a);
    for b=1:3
        right = choice(next,b);
        path = relative(next(right),previous(left)).';
        invalid = piece(left)==piece.' | piece==piece(right).';
        path(invalid) = inf;
        path = path+near(previous,a)./scale(previous)+(near(next,b)./scale(next)).';
        best = min(best,path);
    end
end
% A boundary join has just one incident square. Cap a missing path
% at three runner-up costs to avoid excluding such an edge.
context = min(3,min(best,best.'))/3;
cost = distance.*(1+context)/2;
end
