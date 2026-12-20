function y=box(a,n)
b=jigsaw_auto.pixels.surround(a,[1 1]*floor(n/2),'replicate');
y=cast(conv2(b,ones(n)/n^2,'valid'),'like',a);
end
