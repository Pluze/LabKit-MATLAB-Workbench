function y=shrink(a,f)
if all(f(:))
    after=floor(size(f)/2);
    before=size(f)-1-after;
    y=movmin(movmin(a,[before(1) after(1)],1),[before(2) after(2)],2);
    y=cast(y,'like',a);
else
    y=conv2(double(~a),double(f),'same')==0;
end
end
