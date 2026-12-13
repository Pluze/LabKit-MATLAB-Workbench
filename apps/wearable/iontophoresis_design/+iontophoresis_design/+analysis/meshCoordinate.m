function value=meshCoordinate(value)
% In mm, discard arithmetic noise from subtracting large DXF offsets.
% Use the same precision for layout spans, contact edges and mesh vertices.
value=round(value,10);
end
