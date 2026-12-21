function [links,complete] = rasterContacts(images,masks)
% Estimate relative poses from coincident pixel boundaries on one lattice.
% A contact can have any orientation or position on a nonrectangular board.
n = numel(masks);
rectangles = true;
for k=1:n
    rectangles = rectangles && all(masks{k}(:));
end
profiles = cell(1,n);
for k=1:n
    if rectangles
        profiles{k} = sides(images{k});
    else
        profiles{k} = crossings(masks{k},images{k});
    end
end
blocks = cell(n,n);
for i=1:n
    for j=i+1:n
        if rectangles
            fits = straight(profiles{i},profiles{j});
        else
            fits = curved(profiles{i},profiles{j});
        end
        blocks{i,j} = [repmat([i j],size(fits,1),1) fits];
    end
end
links = vertcat(blocks{:});
complete = rectangles;
if isempty(links)
    links = zeros(0,7);
    return
end
% Trust the common lattice only when strong contacts span the collection.
% Independently resampled pieces still need the similarity search.
strong = links(:,3)<.45;
group = 1:n;
for k=reshape(find(strong),1,[])
    group(group==group(links(k,2))) = group(links(k,1));
end
complete = complete || all(group==group(1));
end

function profile = sides(image)
% Walk clockwise around each rectangle, retaining original coordinates.
[h,w,~] = size(image);
[x,y] = meshgrid(1:w,1:h);
z = complex(x,y);
profile = cell(1,4);
for k=1:4
    edge = reshape(image(:,end,:),h,3);
    inner = reshape(image(:,max(1,end-1),:),h,3);
    face = struct('start',z(1,end),'last',z(end,end),'normal',1i^(k-1), ...
        'edge',edge,'slope',edge-inner,'width',w);
    profile{k} = face;
    image = rot90(image);
    z = rot90(z);
    [h,w,~] = size(image);
end
end

function fits = straight(left,right)
fits = zeros(16,5);
used = 0;
for i=1:4
    a = left{i};
    count = size(a.edge,1);
    % Short ends of long shreds cannot identify the order of strips.
    if count<12 || count<a.width/3
        continue
    end
    for j=1:4
        b = right{j};
        if size(b.edge,1)~=count || count<b.width/3
            continue
        end
        delta = a.edge-flipud(b.edge);
        % Extrapolate to the common edge. Allow a small exposure bias,
        % but exclude blank pairs without a tangential landmark.
        texture = max(max(a.edge)-min(a.edge))+max(max(b.edge)-min(b.edge));
        if texture<.03
            continue
        end
        level = mean(delta,1);
        mismatch = delta+.5*(a.slope-flipud(b.slope));
        cost = sqrt(mean((delta(:)).^2)) + sqrt(mean((mismatch(:)).^2)) + norm(level)/3;
        spin = -a.normal/b.normal;
        t = a.start+a.normal-spin*b.last;
        used = used+1;
        fits(used,:) = [cost real(spin) imag(spin) real(t) imag(t)];
    end
end
fits = fits(1:used,:);
end

function p = crossings(mask,image)
% Each half-integer crossing has one interior and one exterior pixel.
curve = contourc(double(jigsaw_auto.pixels.surround(mask,[1 1])),[.5 .5]);
z = complex(curve(1,2:curve(2,1)),curve(2,2:curve(2,1)))-1-1i;
x = ceil(real(z));
y = ceil(imag(z));
[h,w] = size(mask);
take = x<=w & y<=h;
take(take) = mask(y(take)+(x(take)-1)*h);
normal = 2*(complex(x,y)-z);
normal(take) = -normal(take);
pixel = z-normal/2;
rgb = reshape(image,[],3);
p.z = z(:);
p.normal = normal(:);
p.rgb = rgb(imag(pixel)+(real(pixel)-1)*h,:);
p.forward = signature(normal,1);
p.reverse = signature(normal,-1);
end

function code = signature(normal,direction)
% Eleven successive outward normals form a rotation-invariant base-4 word.
% Ignore straight runs. Their translation along the cut is ambiguous.
code = zeros(size(normal));
for k=1:10
    q = circshift(normal,-direction*k).*conj(normal);
    digit = 1-real(q)+2*(imag(q)<0);
    code = code*4+digit;
end
code = code(:);
end

function fits = curved(a,b)
fits = zeros(0,5);
[i,j] = find(a.forward==b.reverse.' & a.forward>0);
if isempty(i)
    return
end
spin = -a.normal(i).*conj(b.normal(j));
offset = a.z(i)-spin.*b.z(j);
% A true cut repeats the very same rigid transform along its entire arc.
[poses,order] = sortrows([real(spin) imag(spin) real(offset) imag(offset)]);
first = [1;find(any(diff(poses,1,1),2))+1;numel(i)+1];
% Six matching windows imply at least sixteen consecutive samples
% for a single uninterrupted arc. Penalize this minimum by half a unit.
votes = find(diff(first)>=6);
fits = zeros(numel(votes),5);
used = 0;
for k=reshape(votes,1,[])
    ids = order(first(k):first(k+1)-1);
    delta = a.rgb(i(ids),:)-b.rgb(j(ids),:);
    % Absolute deviations limit the effect of isolated ink transitions.
    % A short repeat needs closer color agreement than a long shared cut.
    cost = 2*mean(abs(delta(:)))+3/numel(ids);
    if cost<.8
        used = used+1;
        fits(used,:) = [cost poses(first(k),:)];
    end
end
fits = fits(1:used,:);
end
