function h=histogram256(a)
h=accumarray(double(jigsaw_auto.pixels.bytes(a(:)))+1,1,[256 1]);
end
