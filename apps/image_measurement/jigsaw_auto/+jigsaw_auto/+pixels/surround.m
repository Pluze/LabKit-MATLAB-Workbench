function y=surround(a,p,mode)
if nargin<3,mode=0;end
[h,w,c]=size(a);
r=1-p(1):h+p(1);s=1-p(2):w+p(2);
if isnumeric(mode)||islogical(mode)
    y=repmat(cast(mode,'like',a),numel(r),numel(s),c);
    y(p(1)+(1:h),p(2)+(1:w),:)=a;
elseif strcmp(mode,'symmetric')
    y=a(fold(r,h),fold(s,w),:);
else
    y=a(min(h,max(1,r)),min(w,max(1,s)),:);
end
end
function i=fold(i,n)
i=mod(i-1,2*n)+1;
i=min(i,2*n+1-i);
end
