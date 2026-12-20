function [images,masks,key] = fragmentCapture(images,masks,key,seed)
% Photograph the cutouts separately with a shared illumination direction.
% Resampling and exposure differ between shots. Do not pass transforms to
% registration. The key maps each new cutout back to original coordinates.
stream = RandStream('mt19937ar','Seed',seed);
n = numel(images);
scale = .88+.24*rand(stream,1,n);
angle = 360*rand(stream,1,n);
light = 2*pi*rand(stream);
for k=1:n
    dims = round(size(masks{k})*scale(k));
    mask = jigsaw_auto.pixels.resize(masks{k},dims,'nearest')>.5;
    mask = jigsaw_auto.pixels.rotate(mask,angle(k),'nearest',[])>.5;
    rgb = jigsaw_auto.pixels.resize(images{k},dims,'bilinear');
    rgb = jigsaw_auto.pixels.rotate(rgb,angle(k),'bilinear',[]);
    [x,y] = meshgrid(linspace(-1,1,size(mask,2)),linspace(-1,1,size(mask,1)));
    u = x*cos(light)+y*sin(light);
    glare = .30*exp(-((u-.6)/.28).^2-(y/.75).^2)*rand(stream);
    gain = .87+.2*rand(stream)-.08*u;
    rgb = (rgb.*(1-glare)+glare).*gain+.005*randn(stream,size(rgb));
    images{k} = uint8(255*rgb);
    masks{k} = mask;
end
key.rotation = key.rotation.*exp(1i*pi*angle/180)./scale;
end
