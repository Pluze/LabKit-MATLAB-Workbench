function z = projectPhoto(point,shear,slope)
q = (point-shear*conj(point))/(1-abs(shear)^2);
z = q./(1-real(q*conj(slope)));
end
