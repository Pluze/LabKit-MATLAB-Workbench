function [photo,labels,poses]=tabletopPhoto(art,grid,seed,tilt,falloff,gloss,spacing,surface,style,focal,roll)
% Back-project a pinhole camera onto one plane. Source coordinates use
% column-major tile IDs. Keep masks and centers out of the solver input.
if nargin<8
    surface="paper";
end
if nargin<9
    style="Grid";
end
stream=RandStream('mt19937ar','Seed',seed);
n=prod(grid);
h=1200;w=1600;
if nargin<10
    focal=1540;
end
[x,y]=meshgrid((1:w)-(w+1)/2,(1:h)-(h+1)/2);
depth=max(grid)*spacing*1.59;
if nargin<11
    roll=0;
end
sensorX=x*cosd(roll)+y*sind(roll);
sensorY=y*cosd(roll)-x*sind(roll);
den=focal*cosd(tilt)+sensorY*sind(tilt);
X=sensorX*depth*cosd(tilt)./den;
Y=sensorY*depth./den;
% Each internal cut owns one circular tab with a narrower neck.
pitch=180;
[rows,cols]=ndgrid(((1:grid(1)*pitch)-.5)/pitch,((1:grid(2)*pitch)-.5)/pitch);
owner=floor(rows)+1+grid(1)*floor(cols);
if style=="Grid"
    for k=1:n
        [i,j]=ind2sub(grid,k);
        if i<grid(1),cut(rows-i,cols-j+.5,k,k+1);end
        if j<grid(2),cut(cols-j,rows-i+.5,k,k+grid(1));end
    end
else
    [~,~,~,owner]=jigsaw_auto.assembly.cutArtwork(art,grid,seed+401,style);
    pitch=size(owner,1)/grid(1);
end
art=jigsaw_auto.pixels.resize(labkit.image.im2double(art),size(owner),'bilinear');
labels=zeros(h,w);
poses=zeros(n,4);
ink=zeros(h,w,3);
% Random sequential packing, rejecting cropped or contacting contours.
centers=zeros(n,2);
reserved=false(h,w);
for k=1:n
    for attempt=1:1500
        u=(rand(stream)-.5)*grid(2)*spacing;
        v=(rand(stream)-.5)*grid(1)*spacing;
        if any(hypot(centers(1:k-1,1)-u,centers(1:k-1,2)-v)<1.03),continue,end
        a=2*pi*rand(stream);
        scale=focal/(depth-v*sind(tilt));
        cx=(w+1)/2+scale*u*cosd(roll)-scale*v*cosd(tilt)*sind(roll);
        cy=(h+1)/2+scale*u*sind(roll)+scale*v*cosd(tilt)*cosd(roll);
        radius=ceil(1.65*scale);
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
        if style~="Grid" && any(reserved(dst)),continue,end
        centers(k,:)=[u v];
        poses(k,:)=[k cx cy -a-roll*pi/180];
        labels(dst)=k;
        if style~="Grid"
            % Allow shadow contact but leave room for the actual paper.
            reserved(rr,cc)=jigsaw_auto.pixels.expand(labels(rr,cc)>0,ones(19));
        end
        for channel=0:2
            ink(dst+channel*w*h)=art(src(take)+channel*numel(owner));
        end
        break
    end
    assert(poses(k,1)==k,'Packing failed. Increase spacing or change seed.');
end
% Vary illumination independently of the board and camera axes.
azimuth=2*pi*rand(stream);
u=x*cos(azimuth)+y*sin(azimuth);
v=y*cos(azimuth)-x*sin(azimuth);
light=1-falloff*(.5+u/hypot(w,h)).^2;
switch surface
    case "paper"
        texture=.95-.04*(Y+.18*X>1)-.08*exp(-((Y+.18*X-1)/.016).^2);
        tint=[1 .98 .94];
    case "wood"
        grain=Y+.06*sin(2*X)+.02*sin(5*X+Y);
        texture=.62+.028*sin(42*grain)+.04*sin(12*grain+sin(X));
        tint=[1 .73 .51];
    case "mat"
        texture=.31+.012*randn(stream,h,w);
        tint=[.78 .91 1];
    otherwise
        error("jigsaw_auto:Surface","Choose paper, wood or mat.");
end
mask=labels>0;
% Cast the shadow away from the light. A narrower dark sidewall stays
% visible at oblique camera angles even under diffuse illumination.
offset=round(8*[sin(azimuth) cos(azimuth)]);
shadow=jigsaw_auto.pixels.gaussian(circshift(double(mask),offset),5);
side=circshift(mask,[max(1,round(6*sind(tilt))) 0]);
texture(side)=.28;
shine=gloss*exp(-((u+.16*w)/(.14*w)).^2-((v-.12*h)/(.23*h)).^2);
if style~="Grid"
    % A second, narrow reflection follows the light rather than the print.
    shine=min(.95,shine+.42*gloss*exp(-((v+.16*h)/(.032*h)).^2-(u/(.3*w)).^2));
    light=light.*(1-.11*(x.^2+y.^2)/hypot(w/2,h/2)^2);
    texture=texture+.012*jigsaw_auto.pixels.gaussian(randn(stream,h,w),1);
end
table=texture.*(1-.32*shadow).*reshape(tint,1,1,3);
photo=(table.*(~mask)+ink.*(1-shine)+shine.*mask).*light;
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
