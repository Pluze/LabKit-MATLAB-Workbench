function f=footprint(kind,r,varargin)
if strcmp(kind,'square'), f=ones(r);return,end
[x,y]=meshgrid(-r:r);
if strcmp(kind,'diamond'), f=abs(x)+abs(y)<=r;else, f=x.^2+y.^2<=r^2;end
end
