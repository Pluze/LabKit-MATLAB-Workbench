function out=rotate(a,degrees,method,~)
[h,w,c]=size(a);
cs=cosd(degrees);sn=sind(degrees);
dims=ceil([h w]*abs([cs sn;sn cs]));
[x,y]=meshgrid((1:dims(2))-(dims(2)+1)/2,(1:dims(1))-(dims(1)+1)/2);
u=x*cs-y*sn+(w+1)/2;v=x*sn+y*cs+(h+1)/2;
if strcmp(method,'bilinear'),method='linear';end
out=zeros([dims c],'like',a);
for k=1:c
    out(:,:,k)=interp2(double(a(:,:,k)),u,v,method,0);
end
end
