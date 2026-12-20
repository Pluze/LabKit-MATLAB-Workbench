function y=bytes(a)
if isa(a,'uint8'),y=a;else,y=uint8(255*labkit.image.im2double(a));end
end
