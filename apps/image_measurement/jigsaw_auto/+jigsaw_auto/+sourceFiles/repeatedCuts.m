function cuts = repeatedCuts(rgb,score,shade)
% A weak threshold keeps pale print. A strong threshold without closing
% separates close neighbors. Resolve both against one camera, not the
% number of pieces or the dimensions of the as-yet unknown picture.
cuts = [];
[h,w] = size(score);
mid = complex(w+1,h+1)/2;
span = max(h,w);
body = max(score/2,-shade/.25)>.7;
main = shapes(jigsaw_auto.pixels.closeMask( ...
    jigsaw_auto.pixels.openMask(body,ones(3)),ones(5)),mid);
% Require four observations per shared camera and size parameter.
minimum = 24;
if size(main,1)<minimum
    return
end
area = real(main(:,1));
compact = min(1,real(main(:,5))).^4;
[slope,shear,~,weight] = jigsaw_auto.assembly.areaPlane(area,main(:,2),span,compact);
inliers = weight>.3*max(weight);
% Surface texture may produce more components than the paper. Test
% the supported area, so a small island has only a small vote.
if nnz(inliers)<minimum || sum(area(inliers))<sum(area)/2
    return
end
[~,~,areas,lengths] = measure(main(inliers,:),shear,slope);
scale = median(areas);
ratio = median(lengths.^2./areas);
if ratio<1.8
    dims = sqrt(scale);
else
    dims = sqrt(scale*[ratio 1/ratio]);
end
if min(dims)<7 || max(dims)>12*min(dims)
    return
end
% Between the measured noise floor and a quarter of the upper decile
% of the observed foreground. Preserve narrow, high-confidence gaps.
level = max(1.25,min(3,jigsaw_auto.assembly.qtl(score(1:3:end,1:3:end),.95)/4));
cores = shapes(jigsaw_auto.pixels.openMask(score>1.5*level,ones(3)),mid);
% A pale face may have almost the same intensity as the table.
% Test it against the color distribution along the image border.
% Admit only shapes within a factor of about 1.4 of the inferred area.
material = jigsaw_auto.sourceFiles.tableMask(jigsaw_auto.pixels.bytes(rgb),2);
faint = shapes(material,mid);
[~,~,weakArea] = measure(faint,shear,slope);
candidates = [cores;main;faint(weakArea>.70*scale & weakArea<1.45*scale,:)];
[center,axis,area] = measure(candidates,shear,slope);
good = area>.075*scale & area<1.9*scale & real(candidates(:,5))>.45;
if nnz(good)<minimum
    return
end
model = jigsaw_auto.assembly.fitFaces(labkit.image.im2double(rgb),mid, ...
    center(good),axis(good),dims,shear,slope,true);
if min(model.dims)<6 || abs(model.shear)>.16 || abs(model.slope)*span>1 || ...
        any(~isfinite([model.dims model.shear model.slope]))
    return
end
supportField = max(double(score)/level,-double(shade)/.16);
keep = separate(model,area(good),max(supportField,double(material)));
if numel(keep)<minimum
    return
end
model.center = model.center(keep);
model.axis = model.axis(keep);
model.quality = model.quality(keep);
cuts = extract(rgb,model,minimum);
end

function table = shapes(binary,mid)
cc = jigsaw_auto.pixels.components(jigsaw_auto.pixels.fill(binary,'holes'));
table = zeros(cc.NumObjects,5);
for k=1:cc.NumObjects
    ids = cc.PixelIdxList{k};
    if numel(ids)<120
        continue
    end
    [y,x] = ind2sub(size(binary),ids);
    if min(x)<3 || min(y)<3 || max(x)>size(binary,2)-2 || max(y)>size(binary,1)-2
        continue
    end
    z = complex(x,y)-mid;
    center = mean(z);
    local = z-center;
    axis = exp(.5i*angle(mean(local.^2)));
    point = local/axis;
    length = sqrt(12*mean(real(point).^2));
    width = sqrt(12*mean(imag(point).^2));
    if length<1.9*width
        axis = exp(.25i*angle(-mean(local.^4)));
    end
    table(k,:) = [numel(z) center axis length numel(z)/max(1,length*width)];
end
table = table(real(table(:,1))>0,:);
end

function [center,axis,area,length] = measure(table,shear,slope)
z = table(:,2);
scale = 1./(1+real(z*conj(slope)));
center = (z+shear*conj(z)).*scale;
tip = z+table(:,3);
along = (tip+shear*conj(tip))./(1+real(tip*conj(slope)))-center;
axis = along./max(eps,abs(along));
area = real(table(:,1)).*scale.^3*(1-abs(shear)^2);
length = real(table(:,4)).*abs(along);
end

function keep = separate(model,area,score)
% The predicted rectangle should contain material and be surrounded by
% visible desk. Compare a sample of its interior with a ring outside it.
c = model.center;
u = model.axis;
length = model.dims(1);
width = model.dims(end);
step = linspace(-.42,.42,11);
grid = length*step.'+1i*width*step;
frame = [length/2+4+1i*width*step 1i*(width/2+4)+length*step];
inside = support(model,c+u.*grid(:).',score);
outside = support(model,c+u.*[frame -frame],score);
merit = inside-outside+2*model.quality-.25*abs(log(area/(length*width)));
[~,order] = sort(merit,'descend');
keep = zeros(numel(order),1);
count = 0;
for j=1:numel(order)
    i = order(j);
    if merit(i)<.44
        break
    end
    % Test the separating axes of both rectangles. A slight intersection
    % at a blurred corner should not discard two distinct observations.
    prior = keep(1:count);
    delta = c(prior)-c(i);
    a = delta/u(i);
    b = delta./u(prior);
    relative = u(i)./u(prior);
    x = .41*(length*(1+abs(real(relative)))+width*abs(imag(relative)));
    y = .41*(width*(1+abs(real(relative)))+length*abs(imag(relative)));
    if ~any(abs(real(a))<x & abs(imag(a))<y & abs(real(b))<x & abs(imag(b))<y)
        count = count+1;
        keep(count) = i;
    end
end
keep = keep(1:count);
end

function value = support(model,grid,score)
z = jigsaw_auto.assembly.projectPhoto(grid,model.shear,model.slope)+model.mid;
x = max(1,min(size(score,2),real(z)));
y = max(1,min(size(score,1),imag(z)));
value = mean(min(1,interp2(score,x,y,'linear')),2);
end

function cuts = extract(rgb,m,minimum)
cuts = [];
len = m.dims(1);
width = m.dims(end);
ends = (len*[-1 1 1 -1]+1i*width*[-1 -1 1 1])/2;
corners = jigsaw_auto.assembly.projectPhoto(m.center+m.axis.*ends,m.shear,m.slope)+m.mid;
n = numel(m.center);
[h,w] = size(rgb,[1 2]);
taken = false(h,w);
images = cell(1,n);
masks = images;
origins = ones(n,3);
accepted = false(n,1);
for k=1:n
    x = max(1,floor(min(real(corners(k,:))))):min(w,ceil(max(real(corners(k,:)))));
    y = max(1,floor(min(imag(corners(k,:))))):min(h,ceil(max(imag(corners(k,:)))));
    z = x+1i*y.'-m.mid;
    flat = (z+m.shear*conj(z))./(1+real(z*conj(m.slope)));
    p = (flat-m.center(k))/m.axis(k);
    mask = abs(real(p))<len/2 & abs(imag(p))<width/2;
    % Candidates are ordered by observed support. At a grazing
    % contact assign each sensor sample to the better-supported cut.
    % Reject overlap beyond a one-pixel band along the short edge.
    overlap = mask & taken(y,x);
    if nnz(mask)<4 || nnz(overlap)>nnz(mask)/len
        continue
    end
    accepted(k) = true;
    mask(overlap) = false;
    taken(y,x) = mask | taken(y,x);
    masks{k} = mask;
    images{k} = rgb(y,x,:);
    origins(k,:) = [1 x(1) y(1)];
end
if nnz(accepted)<minimum
    return
end
m.center = m.center(accepted);
m.axis = m.axis(accepted);
m.quality = m.quality(accepted);
cuts = struct('masks',{masks(accepted)},'images',{images(accepted)},'origins',origins(accepted,:),'faces',m);
end
