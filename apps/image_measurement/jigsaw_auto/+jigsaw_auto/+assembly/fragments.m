function result=fragments(images,masks)
% Register unequal, irregular pieces in continuous image coordinates.
% A complex similarity and a translation map each source into the mosaic.
n=numel(images);
if n<2 || numel(masks)~=n,error("jigsaw_auto:Fragments","Supply at least two masked pieces.");end
contours=cell(n,1);colors=contours;inside=contours;
for k=1:n
    mask=logical(masks{k});
    if ~isequal(size(mask),size(images{k},[1 2])) || nnz(mask)<64
        error("jigsaw_auto:Mask","Each mask must match its image and contain at least 64 pixels.");
    end
    images{k}=labkit.image.im2double(images{k});
    if ismatrix(images{k}),images{k}=repmat(images{k},1,1,3);end
    [y,x]=find(mask);
    inside{k}=complex(x,y);
    [contours{k},colors{k}]=outline(mask,images{k});
end
% Evaluate opposed contour windows, with longer and more distinctive cuts
% favored over coincidental short straight contacts.
links=zeros(6*n*(n-1),7);count=0;
for i=1:n
    for j=i+1:n
        match=scaledContacts(contours{i},contours{j},colors{i},colors{j});
        links(count+(1:size(match,1)),:)=[repmat([i j],size(match,1),1) match];
        count=count+size(match,1);
    end
end
links=sortrows(links(1:count,:),3);
group=1:n;rotation=ones(1,n);shift=zeros(1,n);
joins=zeros(n-1,2);joined=0;
for k=1:size(links,1)
    i=links(k,1);j=links(k,2);
    if group(i)==group(j),continue,end
    left=find(group==group(i));right=find(group==group(j));
    spin=rotation(i)*complex(links(k,4),links(k,5))/rotation(j);
    offset=shift(i)+rotation(i)*complex(links(k,6),links(k,7))-spin*shift(j);
    trial=rotation;trial(right)=spin*rotation(right);
    % Bound the scale span of the whole group, preventing drift through
    % chains of weak pairwise registrations.
    scales=abs(trial([left right]));
    if max(scales)>1.5*min(scales)
        continue
    end
    move=shift;move(right)=spin*shift(right)+offset;
    if collision(left,right,trial,move,inside,masks),continue,end
    rotation=trial;shift=move;group(right)=group(i);
    joined=joined+1;joins(joined,:)=[i j];
    if joined==n-1,break,end
end
% Lay disconnected components side by side without inventing joins.
cursor=1;
for id=unique(group)
    ids=find(group==id);
    [lo,hi]=boundsOf(ids,inside,rotation,shift);
    shift(ids)=shift(ids)+cursor+1i-lo;
    cursor=cursor+real(hi-lo)+12;
end
[~,hi]=boundsOf(1:n,inside,rotation,shift);
dims=ceil([imag(hi) real(hi)]);
labels=zeros(dims,'uint32');pixels=ones([dims 3],'single');
for k=1:n
    [lo,hi]=boundsOf(k,inside,rotation,shift);
    [x,y]=meshgrid(max(1,floor(real(lo))):ceil(real(hi)),max(1,floor(imag(lo))):ceil(imag(hi)));
    z=(complex(x,y)-shift(k))/rotation(k);
    [take,src]=lookup(z,masks{k});
    dst=y(take)+dims(1)*(x(take)-1);
    labels(dst)=k;
    for c=0:2
        pixels(dst+c*numel(labels))=images{k}(src+c*numel(masks{k}));
    end
end
result=struct('image',pixels,'labels',labels,'board',[],'foreground',[], ...
    'cost',[],'matrix',[],'joins',[],'groups',group,'connections',joins(1:joined,:), ...
    'rotation',rotation./abs(rotation),'scale',abs(rotation),'shift',shift);
end

function [z,color]=outline(mask,image)
padded=jigsaw_auto.pixels.surround(jigsaw_auto.pixels.fill(mask,'holes'),[1 1]);
curve=contourc(double(padded),[.5 .5]);
if size(curve,2)~=curve(2,1)+1,error("jigsaw_auto:Mask","Use one connected outline per piece.");end
z=complex(curve(1,2:end)-1,curve(2,2:end)-1);
if sum(imag(conj(z(1:end-1)).*z(2:end)))<0,z=fliplr(z);end
distance=[0 cumsum(abs(diff(z)))];
z=interp1(distance,z,0:1:distance(end)-1);
tangent=circshift(z,-3)-circshift(z,3);
sample=z+2i*tangent./max(abs(tangent),eps);
x=max(1,min(size(mask,2),round(real(sample))));
y=max(1,min(size(mask,1),round(imag(sample))));
rgb=reshape(image,[],3);
color=rgb(y+(x-1)*size(mask,1),:);
end

function matches=scaledContacts(a,b,ca,cb)
% A photo may sample a cut more densely than its neighbor. Search reciprocal
% scale steps in arc length, retaining the same number of proposals per pair.
scales=1.12.^(-3:3);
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
end

function matches=contacts(a,b,ca,cb)
matches=zeros(0,5);
% Sample overlapping windows in pixel arc length. Reject flat,
% textureless edges that cannot determine a tangential displacement.
width=min(96,floor(min(numel(a),numel(b))/5));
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
bend=abs(A(round(end/2),:)-(A(1,:)+A(end,:))/2);
score=sqrt(error2)+8*sqrt(max(0,color)) + 2./(1+bend);
score(error2>4 | color>.045 | bend<1.5)=inf;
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

function conflict=collision(left,right,rotation,shift,inside,masks)
conflict=true;
for i=left
    for j=right
        z=(inside{j}*rotation(j)+shift(j)-shift(i))/rotation(i);
        hit=lookup(z,masks{i});
        % Quantization can share a thin rim, never a substantial interior.
        if nnz(hit)>.025*min(numel(inside{i}),numel(inside{j})),return,end
    end
end
conflict=false;
end

function [take,src]=lookup(z,mask)
x=round(real(z));y=round(imag(z));
take=find(x>=1 & x<=size(mask,2) & y>=1 & y<=size(mask,1));
src=y(take)+(x(take)-1)*size(mask,1);
keep=mask(src);take=take(keep);src=src(keep);
end

function [lo,hi]=boundsOf(ids,inside,rotation,shift)
x=inf;y=inf;u=-inf;v=-inf;
for k=ids
    z=inside{k}*rotation(k)+shift(k);
    x=min(x,min(real(z)));y=min(y,min(imag(z)));
    u=max(u,max(real(z)));v=max(v,max(imag(z)));
end
lo=complex(x,y);hi=complex(u,v);
end
