function result=fragments(images,masks,sharedPlane,matchable,optimize)
% Register unequal, irregular pieces in continuous image coordinates.
% A complex similarity and a translation map each source into the mosaic.
scales = 1.05.^(-7:7);
if nargin>=3 && sharedPlane
    scales = 1;
end
n=numel(images);
if nargin<4,matchable=true(1,n);end
if nargin<5,optimize=true;end
if n<2 || numel(masks)~=n,error("jigsaw_auto:Fragments","Supply at least two masked pieces.");end
for k=1:n
    mask=logical(masks{k});
    if ~isequal(size(mask),size(images{k},[1 2])) || nnz(mask)<64
        error("jigsaw_auto:Mask","Each mask must match its image and contain at least 64 pixels.");
    end
    images{k}=labkit.image.im2double(images{k});
    if ismatrix(images{k}),images{k}=repmat(images{k},1,1,3);end
    if matchable(k)
        mask = jigsaw_auto.assembly.connectedCut(mask);
        if isempty(mask)
            error("jigsaw_auto:Mask","Use one connected outline per piece.");
        end
    end
    masks{k}=mask;
end
if nargin<3 && n>=3
    [pixelLinks,complete] = jigsaw_auto.assembly.rasterContacts(images,masks);
    if complete
        links = sortrows(pixelLinks,3);
        result = jigsaw_auto.assembly.fragmentLayout(images,masks,links,zeros(0,2),zeros(0,2),optimize);
        return
    end
end
contours=cell(n,1);colors=contours;
for k=1:n
    if matchable(k)
        [contours{k},colors{k}]=outline(masks{k},images{k});
    end
end
% Evaluate opposed contour windows, with longer and more distinctive cuts
% favored over coincidental short straight contacts.
links=zeros(6*n*(n-1),7);count=0;
for i=1:n
    if ~matchable(i),continue,end
    for j=i+1:n
        if ~matchable(j),continue,end
        match=scaledContacts(contours{i},contours{j},colors{i},colors{j},n==2,scales);
        links(count+(1:size(match,1)),:)=[repmat([i j],size(match,1),1) match];
        count=count+size(match,1);
    end
end
links=sortrows(links(1:count,:),3);
result = jigsaw_auto.assembly.fragmentLayout(images,masks,links,zeros(0,2),zeros(0,2),optimize);
end

function [z,color]=outline(mask,image)
padded=jigsaw_auto.pixels.surround(jigsaw_auto.pixels.fill(mask,'holes'),[1 1]);
curve=contourc(double(padded),[.5 .5]);
if size(curve,2)~=curve(2,1)+1,error("jigsaw_auto:Mask","Use one connected outline per piece.");end
z=complex(curve(1,2:end)-1,curve(2,2:end)-1);
if sum(imag(conj(z(1:end-1)).*z(2:end)))<0,z=fliplr(z);end
% Smooth digitization steps on a circular contour before measuring arc.
% Otherwise the diagonal pixel staircase changes a cut's apparent scale.
z=z(1:end-1);
% A closed isoline has no intrinsic start. Anchor the arc samples to the
% bottom crossing nearest a vertical crop edge. Prefer left on a tie.
column = ceil(min(real(z)));
right = floor(max(real(z)));
if size(mask,2)+1-right<column
    column = right;
end
[~,start] = max(imag(z).*(real(z)==column));
z = circshift(z,1-start);
span=max(2,round(numel(z)/160));
z=movmean([z(end-span+1:end) z z(1:span)],2*span+1);
z=z(span+1:end-span);
z=[z z(1)];
distance=[0 cumsum(abs(diff(z)))];
z=interp1(distance,z,0:1:distance(end)-1);
tangent=circshift(z,-3)-circshift(z,3);
sample=z+1i*max(2,span)*tangent./max(abs(tangent),eps);
x=max(1,min(size(mask,2),round(real(sample))));
y=max(1,min(size(mask,1),round(imag(sample))));
rgb=reshape(image,[],3);
color=rgb(y+(x-1)*size(mask,1),:);
end

function matches=scaledContacts(a,b,ca,cb,isolatedPair,scales)
% A photo may sample a cut more densely than its neighbor. Search reciprocal
% scale steps in arc length, retaining the same number of proposals per pair.
% Normalize large scans to a similar sample density. Preserve the
% similarity transform in original coordinates when returning candidates.
stride=max(1,round(min(numel(a),numel(b))/400));
a=a(1:stride:end)/stride;
b=b(1:stride:end)/stride;
ca=ca(1:stride:end,:);
cb=cb(1:stride:end,:);
pool=cell(numel(scales),1);
for index=1:numel(scales)
    scale=scales(index);
    sites=1:1/scale:numel(b);
    sampled=interp1(1:numel(b),b,sites);
    candidate=contacts(a,scale*sampled,ca,cb(round(sites),:));
    if isempty(candidate)
        continue
    end
    % Favor native resolution within the contour quantization error.
    candidate(:,1)=candidate(:,1)+abs(log(scale));
    candidate(:,2:3)=scale*candidate(:,2:3);
    pool{index}=candidate;
end
matches=vertcat(pool{:});
if isempty(matches)
    matches=zeros(0,5);
    return
end
matches=sortrows(matches,1);
matches=matches(1:min(12,end),:);
% Two pieces have no other contact to constrain scale. For larger
% assemblies preserve the measurements until the joint fit.
if isolatedPair
    matches=refit(matches,a,b);
end
matches(:,4:5)=stride*matches(:,4:5);
end

function matches=contacts(a,b,ca,cb)
matches=zeros(0,5);
% Sample overlapping windows in pixel arc length. Reject flat,
% textureless edges that cannot determine a tangential displacement.
width=min(200,floor(min(numel(a),numel(b))/5));
if width<12,return,end
stride=max(1,ceil(max(numel(a),numel(b))/450));
ia=mod((0:stride:numel(a)-1)+(0:width)',numel(a))+1;
ib=mod((0:stride:numel(b)-1)-(0:width)',numel(b))+1;
A=a(ia);B=b(ib);
ma=mean(A);mb=mean(B);
A=A-ma;B=B-mb;
cross=B'*A;
error2=max(0,sum(abs(B).^2)' + sum(abs(A).^2)-2*abs(cross))/(width+1);
color=zeros(size(error2));
for c=1:3
    X=reshape(ca(ia(:),c),size(ia));Y=reshape(cb(ib(:),c),size(ib));
    color=color+(sum(Y.^2)'+sum(X.^2)-2*Y'*X)/(3*(width+1));
end
bendA=abs(A(round(end/2),:)-(A(1,:)+A(end,:))/2);
bendB=abs(B(round(end/2),:)-(B(1,:)+B(end,:))/2);
bend=min(bendA,bendB');
score=sqrt(error2)+8*sqrt(max(0,color)) + 2./(1+bend);
score(error2>4 | color>.045 | bend<max(1.5,width*.035))=inf;
matches=zeros(12,5);count=0;
for k=1:12
    [cost,index]=min(score(:));
    if ~isfinite(cost),break,end
    [j,i]=ind2sub(size(score),index);
    angle=cross(index)/abs(cross(index));
    offset=ma(i)-angle*mb(j);
    % Extend a promising fit in both directions while the boundaries agree.
    run=-width:2*width;
    u=a(mod(ia(1,i)-1+run,numel(a))+1);
    v=b(mod(ib(1,j)-1-run,numel(b))+1);
    support=abs(u-angle*v-offset)<2;
    if nnz(support)>width
        u=u(support);v=v(support);
        corr=sum(conj(v-mean(v)).*(u-mean(u)));
        angle=corr/abs(corr);
        offset=mean(u)-angle*mean(v);
        cost=cost*width/nnz(support);
    end
    count=count+1;
    matches(count,:)=[cost real(angle) imag(angle) real(offset) imag(offset)];
    radius=ceil(width/(4*stride));
    score(max(1,j-radius):min(end,j+radius),max(1,i-radius):min(end,i+radius))=inf;
end
matches=matches(1:count,:);
end

function matches = refit(matches,a,b)
% Project nearby opposed contours onto their normals. Along-edge nearest
% pixels are ambiguous on smooth sections, normal distances are informative.
tangent = circshift(a,-3)-circshift(a,3);
normal = 1i*tangent./max(abs(tangent),eps);
for k=1:size(matches,1)
    initial = complex(matches(k,2),matches(k,3));
    spin = initial;
    offset = complex(matches(k,4),matches(k,5));
    placed = b*spin+offset;
    [distance,nearest] = min(abs(a(:)-placed),[],1);
    take = find(distance<4);
    % Short arcs cannot constrain a free scale reliably. Require more
    % than the search window (one fifth of the smaller perimeter).
    minimumSupport = max(28,ceil(min(numel(a),numel(b))/4));
    if numel(take)<minimumSupport
        continue
    end
    around = mod(nearest(take)-1+(-5:5)',numel(a))+1;
    for step=1:4
        placed = b(take)*spin+offset;
        [distance,index] = min(abs(a(around)-placed),[],1);
        ids = around(index+(0:numel(index)-1)*size(around,1));
        inlier = distance<3;
        if nnz(inlier)<minimumSupport
            break
        end
        unitNormal = normal(ids(inlier)).';
        source = b(take(inlier)).';
        target = a(ids(inlier)).';
        z = conj(unitNormal).*source;
        design = [real(z) -imag(z) real(unitNormal) imag(unitNormal)];
        if rank(design)<4
            break
        end
        fit = design\real(conj(unitNormal).*target);
        candidate = complex(fit(1),fit(2));
        move = complex(fit(3),fit(4));
        if abs(candidate/initial-1)>.08 || abs(move-offset)>12
            break
        end
        spin = candidate;
        offset = move;
    end
    matches(k,2:5) = [real(spin) imag(spin) real(offset) imag(offset)];
end
end
