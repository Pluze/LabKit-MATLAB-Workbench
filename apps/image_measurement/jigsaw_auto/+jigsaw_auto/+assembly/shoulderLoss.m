function loss = shoulderLoss(contour)
% Measure how far nominally straight flanks depart from the tile footprint.
% Skip corners and the central tab. A tenth of the pitch averaged over
% all four edges exceeds ordinary pixel quantization at the working scale.
pitch = size(contour,2);
outer = round(.06*pitch):round(.21*pitch);
offset = mean(abs(contour(:,[outer pitch+1-outer])),2);
loss = mean(reshape(offset,4,[]),1);
end
