function [u,v]=inversePoints(H,x,y)
z=H(3,1)*x+H(3,2)*y+H(3,3);
u=(H(1,1)*x+H(1,2)*y+H(1,3))./z;
v=(H(2,1)*x+H(2,2)*y+H(2,3))./z;
end
