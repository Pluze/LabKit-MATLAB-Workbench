function v = transportBand(a,offset)
% Follow an isophote to the common seam without extending past a corner.
[n,width,~] = size(a);
col = max(1,min(width,(1:width)+offset));
lo = min(width-1,floor(col));
delta = col-lo;
index = (1:n).'+(lo-1)*n;
v = zeros(size(a));
for channel=1:3
    band = a(:,:,channel);
    v(:,:,channel) = (1-delta).*band(index)+delta.*band(index+n);
end
end
