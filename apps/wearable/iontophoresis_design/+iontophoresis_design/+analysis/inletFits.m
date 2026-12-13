function valid=inletFits(r,x,y,radius)
% Accept tangency at the outer cell faces. Subtracting translated grid
% coordinates can lose one spacing unit of the original floating-point scale.
scale=max(abs([r.x(1) r.x(end) r.y(1) r.y(end) r.step radius]));
inset=radius-r.step/2-eps(scale);
valid=min(x-r.x(1),r.x(end)-x)>=inset & min(y-r.y(1),r.y(end)-y)>=inset;
end
