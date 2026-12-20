function cc = components(mask,connectivity)
% Link vertical runs in neighboring columns in column-major order.
if nargin<2, connectivity=8; end
[h,w]=size(mask);
delta=diff([false;mask(:);false]);
first=find(delta==1);
last=find(delta==-1)-1;
cuts=find(mask(1,2:end)&mask(end,1:end-1))*h;
first=sort([first;cuts(:)+1]);
last=sort([last;cuts(:)]);
n=numel(first);
parent=1:n;
pad=double(connectivity==8);
left=1;
for i=1:n
    lo=first(i)-h-min(pad,mod(first(i)-1,h));
    hi=last(i)-h+min(pad,h-1-mod(last(i)-1,h));
    while left<i && last(left)<lo, left=left+1; end
    for k=left:i-1
        if first(k)>hi, break, end
        a=parent(k);
        while parent(a)~=a, a=parent(a); end
        b=parent(i);
        parent(max(a,b))=min(a,b);
        parent(i)=min(a,b);
    end
end
for i=1:n, parent(i)=parent(parent(i)); end
[~,~,group]=unique(parent);
runs=cell(n,1);
for i=1:n, runs{i}=(first(i):last(i))'; end
parts=cell(0,1);
if n>0
    byGroup=accumarray(group(:),(1:n)',[],@(v){sort(v)});
    parts=cellfun(@(idx)vertcat(runs{idx}),byGroup,'UniformOutput',false);
end
cc=struct('Connectivity',connectivity,'ImageSize',[h w],'NumObjects',numel(parts),'PixelIdxList',{reshape(parts,1,[])});
end
