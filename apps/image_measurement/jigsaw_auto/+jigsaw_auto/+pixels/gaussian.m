function y=gaussian(a,sigma,varargin)
padding='replicate';
radius=ceil(2*sigma);
for k=1:2:numel(varargin)
    if strcmp(varargin{k},'Padding'),padding=varargin{k+1};else,radius=floor(varargin{k+1}/2);end
end
radius=[radius(1) radius(end)];
r=-radius(1):radius(1);c=-radius(2):radius(2);
u=exp(-.5*(r/sigma(1)).^2);v=exp(-.5*(c/sigma(end)).^2);
b=jigsaw_auto.pixels.surround(a,radius,padding);
y=cast(conv2(u/sum(u),v/sum(v),double(b),'valid'),'like',a);
end
