function [d,index]=distance(mask)
% Separable Euclidean distance transform. Lower envelope of row parabolas.
[h,w]=size(mask);
row=(1:h)';
up=cummax(row.*mask,1);
down=flipud(cummin(flipud(row+(~mask)*(h+1)),1));
i=row-up;
i(up==0)=Inf;
j=down-row;
j(down>h)=Inf;
up(j<i)=down(j<i);
squared=min(i,j).^2;
d=inf(h,w,'single');
index=zeros(h,w,'uint32');
sites=zeros(1,w);
cuts=zeros(1,w+1);
for y=1:h
    f=squared(y,:);
    count=0;
    for x=find(isfinite(f))
        cut=-Inf;
        while count>0
            prev=sites(count);
            cut=(f(x)-f(prev))/(2*(x-prev))+(x+prev)/2;
            if cut>cuts(count),break,end
            count=count-1;
        end
        count=count+1;
        if count==1,cut=-Inf;end
        cuts(count)=cut;
        sites(count)=x;
    end
    if count==0,continue,end
    cuts(count+1)=Inf;
    pos=1;
    for x=1:w
        if x>cuts(pos+1)
            while x>cuts(pos+1),pos=pos+1;end
        end
        col=sites(pos);
        d(y,x)=sqrt(f(col)+(x-col)^2);
        index(y,x)=up(y,col)+(col-1)*h;
    end
end
end
