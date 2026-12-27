function votes = rimVotes(points,direction)
% Count boundary crossings on straight supports of the convex envelope.
% Dropping three extrema tolerates a stray pixel. A diagonal edge crosses
% both horizontal and vertical sensor lines, so compensate that density.
projection = real((points-mean(points))./direction);
edge = mink(-projection,4,1);
gap = projection+edge(end,:)+.25;
votes = sum(exp(-.5*(gap/.65).^2),1)./(abs(real(direction))+abs(imag(direction)));
end
