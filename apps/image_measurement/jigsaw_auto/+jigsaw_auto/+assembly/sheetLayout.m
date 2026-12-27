function result = sheetLayout(cuts,camera,rgb,fit)
% Assemble once on the fitted sheet. Positions are measured in the
% rectified camera raster, independent of each fragment's bounding box.
result = [];
n = numel(cuts.masks);
seam = fit.contact;
ids = min(seam(:,1:2),[],2)+n*(max(seam(:,1:2),[],2)-1);
count = accumarray(ids,1,[n*n 1]);
% A shared vertex does not define an adjacency. Pool reciprocal samples
% over a fifth of a typical edge (two observations per contact).
active = find(count>=.4*camera.pitch);
[a,b] = ind2sub([n n],active);
reached = false(n,1);
reached(1) = true;
for k=1:n
    bridge = reached(a) | reached(b);
    reached(a(bridge)) = true;
    reached(b(bridge)) = true;
end
if ~all(reached)
    return
end
slope = fit.slope;
shear = fit.shear;
unit = slope/max(eps,abs(slope));
metric = abs(1-shear*conj(unit)^2);
anchor = (camera.center+shear*conj(camera.center))./(1+real(camera.center*conj(slope)));
origin = zeros(n,1);
centroid = zeros(n,1);
tiles = cell(1,n);
masks = cell(1,n);
for k=1:n
    z = camera.contour{k};
    local = (z+shear*conj(z))./(1+real(z*conj(slope)))-anchor(k);
    radius = ceil(max(abs(local))/metric)+2;
    range = -radius:radius;
    origin(k) = (radius+1)*(1+1i);
    q = anchor(k)+metric*(range+1i*range.');
    point = jigsaw_auto.assembly.projectPhoto(q,shear,slope)+camera.mid;
    tiles{k} = jigsaw_auto.assembly.samplePhoto(rgb,point);
    x = real(point)-cuts.origins(k,2)+1;
    y = imag(point)-cuts.origins(k,3)+1;
    padded = double(jigsaw_auto.pixels.surround(cuts.masks{k},[1 1]));
    mask = interp2(padded,x+1,y+1,'linear',0)>.5;
    part = fit.owner==k;
    site = origin(k)+(fit.site(part)-fit.position(k))/(metric*fit.spin(k));
    masks{k} = traceCut(mask,site,fit.outward(part)/fit.spin(k));
    [row,column] = find(masks{k});
    if isempty(row)
        return
    end
    centroid(k) = complex(mean(column),mean(row));
end
center = fit.position/metric+.5+.5i;
spin = fit.spin;
shift = center-origin.*spin;
rotation = spin(b)./spin(a);
offset = (shift(b)-shift(a))./spin(a);
cost = accumarray(ids,seam(:,4),[n*n 1])./max(1,count);
residual = accumarray(ids,seam(:,3),[n*n 1])./max(1,count);
frame = round([fit.height fit.width]/metric);
result = struct('tiles',{tiles},'masks',{masks},'groups',ones(1,n), ...
    'pairs',[a b],'cost',cost(active),'residual',residual(active), ...
    'required',zeros(0,2),'blocked',zeros(0,2),'board',[],'matrix',[], ...
    'reciprocal',false(numel(a),1),'foreground',[],'turns',0);
result.candidates = [a b cost(active) real(rotation) imag(rotation) real(offset) imag(offset)];
result.centers = (centroid.*spin+shift).';
result.rotation = spin.';
result.shift = shift.';
result.scale = ones(1,n);
result.tilt = atan(abs(slope)*camera.span)*180/pi*[real(unit) imag(unit)];
result.sheetSize = frame;
[result.image,result.labels] = jigsaw_auto.assembly.paintFaces(result,frame,false);
end

function mask = traceCut(mask,site,outward)
% Rasterize the local half planes only near the optical boundary. A
% Gaussian of one blur radius smooths stair steps along a diagonal cut.
blur = 1.5;
radius = 2*blur;
span = -radius:radius;
delta = span+1i*span.';
pixel = complex(round(real(site)),round(imag(site)))+delta(:).';
offset = site-pixel;
[h,w] = size(mask);
x = real(pixel);
y = imag(pixel);
active = abs(offset)<=radius & x>=1 & x<=w & y>=1 & y<=h;
index = y(active)+h*(x(active)-1);
distance = real(offset.*conj(outward));
weight = exp(-.5*(abs(offset(active))/blur).^2);
score = accumarray(index,weight.*distance(active),[h*w 1]);
mask(index) = score(index)>0;
% Reprojection can detach a speck of table or the tip of a shadow.
regions = jigsaw_auto.pixels.components(mask,4);
if regions.NumObjects>1
    [~,largest] = max(cellfun(@numel,regions.PixelIdxList));
    mask(:) = false;
    mask(regions.PixelIdxList{largest}) = true;
end
end
