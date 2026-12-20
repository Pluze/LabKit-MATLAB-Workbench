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
cuts=zeros(1,w);
columns=1:w;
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
    % The site changes at the first integer strictly beyond the cut.
    % Several cuts may cross the same pixel. Retain the left site on ties.
    changes=max(1,min(w+1,floor(cuts(1:count))+1));
    position=cumsum(accumarray(changes(:),1,[w+1 1]));
    col=sites(position(1:w));
    d(y,:)=single(sqrt(f(col)+(columns-col).^2));
    index(y,:)=uint32(up(y,col)+(col-1)*h);
end
end
