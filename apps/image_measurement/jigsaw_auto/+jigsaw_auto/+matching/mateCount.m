function count = mateCount(sides)
% Compare the tail of roughly one and a half perimeter lengths per
% direction. The four rotations of the source piece are ineligible.
count = min(sides-4,round(1.5*sqrt(sides)));
end
