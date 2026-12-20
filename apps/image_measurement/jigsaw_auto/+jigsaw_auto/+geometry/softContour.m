function H=softContour(m,x,y,adaptive)
% Integrate fractional pixel coverage through each directed edge strip.
p=size(x,1)/2;w=round(.3*p);
persistent q oldPitch samples scatter
if isempty(oldPitch) || p~=oldPitch
oldPitch=p;
a=p/2-w+1:p/2+w;b=p/2+(1:p);
index=reshape(1:4*p*p,2*p,[]);
q=zeros(2*w,p,4);
for d=1:4
 q(:,:,d)=index(a,b);index=rot90(index);
end
% Neighboring strips share corner samples. Scatter back in the original
% order so integration gives the same result as dense interpolation.
[samples,~,scatter]=unique(q(:));
end
local=nargin>=4 && adaptive;
if local
 x=x(samples);y=y(samples);
else
 x=x(q);y=y(q);
end
[h,k]=size(m);
ix=floor(x);iy=floor(y);

M=zeros(h+2,k+2,'like',m);M(2:end-1,2:end-1)=m;
i=min(h,max(0,iy))+1+(h+2)*min(k,max(0,ix));
dx=x-ix;dy=y-iy;
value=(1-dy).*((1-dx).*M(i)+dx.*M(i+h+2))+dy.*((1-dx).*M(i+1)+dx.*M(i+h+3));
value(ix<0|iy<0|ix>k|iy>h)=0;
if local,value=reshape(value(scatter),size(q));end
H=(reshape(sum(value,1),p,4)'-w)/p;
end
