function loss = contactEvidence(distance)
% A seam replaces two exposed sides. Compare its cost with the
% geometric mean of their runner-up costs. A tie gives no evidence.
ranked = mink(distance,2,1);
other = log(max(eps,ranked(2,:)));
loss = log(max(eps,distance))-.5*(other+other.');
end
