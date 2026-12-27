function values = samplePhoto(rgb,z)
values = zeros(size(z,1),size(z,2),3);
x = max(1,min(size(rgb,2),real(z)));
y = max(1,min(size(rgb,1),imag(z)));
for k=1:3
    values(:,:,k) = interp2(rgb(:,:,k),x,y,'linear');
end
end
