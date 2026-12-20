function turns = sceneTurn(image)
% A photograph has no intrinsic up direction. Use a landscape prior only
% when a broad light-blue sky faces darker green or warm ground.
turns = 0;
if size(image,3)~=3 || min(size(image,[1 2]))<16
    return
end
sample = jigsaw_auto.pixels.resize(labkit.image.im2double(image),[64 64],'bilinear');
red = sample(:,:,1);
green = sample(:,:,2);
blue = sample(:,:,3);
% Require visible channel separation in normalized RGB. Ignore white holes,
% blue water below a blue sky, and ambiguous adjacent sides.
sky = blue>.62 & blue-red>.12 & green>red & blue>green;
ground = green>blue+.07 | red>blue+.12;
votes = false(1,4);
for k=1:4
    top = sky(1:16,:);
    bottom = ground(49:64,:);
    votes(k) = mean(top(:))>.55 && mean(bottom(:))>.45 && ...
        mean(blue(1:16,:),'all')-mean(blue(49:64,:),'all')>.25;
    sky = rot90(sky);
    ground = rot90(ground);
    blue = rot90(blue);
end
if nnz(votes)==1
    turns = find(votes,1)-1;
end
end
