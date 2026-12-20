function y=expand(a,f)
if all(f(:))
    before=floor(size(f)/2);
    after=size(f)-1-before;
    y=movmax(movmax(a,[before(1) after(1)],1),[before(2) after(2)],2);
    y=cast(y,'like',a);
else
    y=conv2(double(a),double(f),'same')>0;
end
end
