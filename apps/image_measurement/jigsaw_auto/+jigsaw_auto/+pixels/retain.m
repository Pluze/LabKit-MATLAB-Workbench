function mask=retain(mask,n)
cc=jigsaw_auto.pixels.components(mask);
for i=find(cellfun(@numel,cc.PixelIdxList)<n)
    mask(cc.PixelIdxList{i})=false;
end
end
