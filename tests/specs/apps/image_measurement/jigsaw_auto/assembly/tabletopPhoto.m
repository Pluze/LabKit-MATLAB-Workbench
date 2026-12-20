function [photo,labels,poses]=tabletopPhoto(art,grid,seed,tilt,falloff,gloss,spacing)
% Back-project a pinhole camera onto one plane. Source coordinates use
% column-major tile IDs. Keep masks and centers out of the solver input.
stream=RandStream('mt19937ar','Seed',seed);
n=prod(grid);
h=1200;w=1600;focal=1540;
[x,y]=meshgrid((1:w)-(w+1)/2,(1:h)-(h+1)/2);
depth=max(grid)*spacing*1.59;
den=focal*cosd(tilt)+y*sind(tilt);
X=x*depth*cosd(tilt)./den;
Y=y*depth./den;
% Each internal cut owns one circular tab with a narrower neck.
pitch=180;
[rows,cols]=ndgrid(((1:grid(1)*pitch)-.5)/pitch,((1:grid(2)*pitch)-.5)/pitch);
owner=floor(rows)+1+grid(1)*floor(cols);
for k=1:n
    [i,j]=ind2sub(grid,k);
    if i<grid(1),cut(rows-i,cols-j+.5,k,k+1);end
    if j<grid(2),cut(cols-j,rows-i+.5,k,k+grid(1));end
end
art=jigsaw_auto.pixels.resize(labkit.image.im2double(art),size(owner),'bilinear');
labels=zeros(h,w);
poses=zeros(n,4);
ink=zeros(h,w,3);
% Random sequential packing, rejecting cropped or contacting contours.
centers=zeros(n,2);
for k=1:n
    for attempt=1:1500
        u=(rand(stream)-.5)*grid(2)*spacing;
        v=(rand(stream)-.5)*grid(1)*spacing;
        if any(hypot(centers(1:k-1,1)-u,centers(1:k-1,2)-v)<1.03),continue,end
        a=2*pi*rand(stream);
        scale=focal/(depth-v*sind(tilt));
        cx=(w+1)/2+scale*u;cy=(h+1)/2+scale*v*cosd(tilt);
        radius=ceil(1.2*scale);
        rr=max(1,floor(cy)-radius):min(h,ceil(cy)+radius);
        cc=max(1,floor(cx)-radius):min(w,ceil(cx)+radius);
        dx=X(rr,cc)-u;dy=Y(rr,cc)-v;
        [i,j]=ind2sub(grid,k);
        r=ceil((i-.5+dy*cos(a)-dx*sin(a))*pitch);
        c=ceil((j-.5+dx*cos(a)+dy*sin(a))*pitch);
        valid=r>0 & r<=size(owner,1) & c>0 & c<=size(owner,2);
        idx=find(valid);
        src=r(idx)+(c(idx)-1)*size(owner,1);
        take=owner(src)==k;
        [ir,ic]=ind2sub(size(valid),idx(take));
        if isempty(ir)||min(ir)==1||max(ir)==numel(rr)||min(ic)==1||max(ic)==numel(cc),continue,end
        dst=rr(ir)+(cc(ic)-1)*h;
        if any(labels(dst)),continue,end
        centers(k,:)=[u v];
        poses(k,:)=[k cx cy -a];
        labels(dst)=k;
        for channel=0:2
            ink(dst+channel*w*h)=art(src(take)+channel*numel(owner));
        end
        break
    end
    assert(poses(k,1)==k,'Packing failed. Increase spacing or change seed.');
end
light=1-falloff*(.6*(x/w+.5)+.4*(y/h+.5)).^2;
paper=.95-.04*(Y+.18*X>1)-.08*exp(-((Y+.18*X-1)/.016).^2);
mask=labels>0;
shadow=jigsaw_auto.pixels.gaussian(circshift(double(mask),[5 3]),5);
side=circshift(mask,[3 1]);
paper(side)=.28;
shine=gloss*exp(-((x+.22*w+.3*y)/(.14*w)).^2-((y-.19*h)/(.23*h)).^2);
photo=paper.*(1-.32*shadow).*reshape([1 .98 .94],1,1,3).*(~mask)+ink.*(1-shine)+shine.*mask;
photo=photo.*light;
for k=1:3
    photo(:,:,k)=jigsaw_auto.pixels.gaussian(photo(:,:,k),1.05);
end
photo=uint8(255*photo+1.7*randn(stream,size(photo)));

    function cut(normal,tangent,first,second)
        direction=2*(rand(stream)>.5)-1;
        t=tangent+.16*(rand(stream)-.5);
        d=direction*normal;
        radius=.09+.055*rand(stream);
        tab=(d-.12).^2+t.^2<radius^2 | (d>=0 & d<.12 & abs(t)<.063);
        if direction>0,owner(tab)=first;else,owner(tab)=second;end
    end
end
