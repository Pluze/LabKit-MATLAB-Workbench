function y=closeMask(a,f)
p=floor(size(f)/2);
b=jigsaw_auto.pixels.surround(a,p,min(a(:)));
y=jigsaw_auto.pixels.shrink(jigsaw_auto.pixels.expand(b,f),f);
y=y(p(1)+(1:size(a,1)),p(2)+(1:size(a,2)));
end
