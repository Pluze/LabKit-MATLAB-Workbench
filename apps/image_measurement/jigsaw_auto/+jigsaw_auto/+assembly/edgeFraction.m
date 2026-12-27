function fraction = edgeFraction(gradient,outside,stride)
% A printed line can be stronger than the cut itself. Compare the normal
% change with variation on both sides of the exterior sample. Retain
% five percent intensity uncertainty on a textureless table.
step = sqrt(mean((outside(1+stride:end,:,:)-outside(1:end-stride,:,:)).^2,3));
tangent = [step(1:stride,:);step]+[step;step(end-stride+1:end,:)];
fraction = gradient./(.05+gradient+tangent);
end
